//! Modelo de dominio y sus invariantes.
//!
//! `NewLap` es lo que *pide* registrarse (no confiable); `Lap` solo se puede
//! construir pasando por `NewLap::validate`, así que cualquier `Lap` que exista en
//! el sistema ya cumple las reglas ("parse, don't validate").

use chrono::{DateTime, Utc};
use uuid::Uuid;

use super::errors::DomainError;

/// Tiempo mínimo creíble de una vuelta. Por debajo es trampa o dato corrupto.
pub const MIN_LAP_MS: i64 = 40_000;
/// Tope de cordura (10 min): evita cronómetros olvidados o desbordes.
pub const MAX_LAP_MS: i64 = 600_000;
/// Longitud máxima de `driver_id`, `driver_name` y `track_id`.
pub const MAX_ID_LEN: usize = 64;
/// Máximo de vueltas por lote de sincronización (protege memoria y transacción).
pub const MAX_BATCH_SIZE: usize = 500;

/// Solicitud de registro tal como llega del exterior.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct NewLap {
    /// UUID generado por el cliente (el móvil, incluso offline). Es la clave de idempotencia.
    pub id: Uuid,
    pub driver_id: String,
    pub driver_name: String,
    pub track_id: String,
    pub lap_ms: i64,
    /// Momento en que se corrió la vuelta en el dispositivo.
    pub recorded_at: DateTime<Utc>,
}

/// Vuelta válida y persistida.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Lap {
    pub id: Uuid,
    pub driver_id: String,
    pub driver_name: String,
    pub track_id: String,
    pub lap_ms: i64,
    pub recorded_at: DateTime<Utc>,
    /// Lo asigna el servidor al recibirla; alimenta `updated_after`.
    pub received_at: DateTime<Utc>,
}

impl Lap {
    /// Dos envíos con el mismo id son "el mismo" si coinciden los datos del cliente.
    /// `received_at` se ignora: lo pone el servidor. Se compara en milisegundos
    /// porque es la precisión que garantiza el JSON del móvil.
    pub fn same_payload_as(&self, other: &Lap) -> bool {
        self.id == other.id
            && self.driver_id == other.driver_id
            && self.driver_name == other.driver_name
            && self.track_id == other.track_id
            && self.lap_ms == other.lap_ms
            && self.recorded_at.timestamp_millis() == other.recorded_at.timestamp_millis()
    }
}

impl NewLap {
    /// Aplica TODAS las invariantes de una vuelta y produce un `Lap` limpio.
    pub fn validate(self, received_at: DateTime<Utc>) -> Result<Lap, DomainError> {
        if self.lap_ms <= MIN_LAP_MS || self.lap_ms > MAX_LAP_MS {
            return Err(DomainError::InvalidLapTime {
                got: self.lap_ms,
                min: MIN_LAP_MS,
                max: MAX_LAP_MS,
            });
        }
        if self.id.is_nil() {
            return Err(DomainError::InvalidField {
                field: "id",
                reason: "no puede ser el UUID nulo".into(),
            });
        }
        let driver_id = clean_text("driver_id", &self.driver_id)?;
        let driver_name = clean_text("driver_name", &self.driver_name)?;
        let track_id = clean_text("track_id", &self.track_id)?;

        Ok(Lap {
            id: self.id,
            driver_id,
            driver_name,
            track_id,
            lap_ms: self.lap_ms,
            recorded_at: self.recorded_at,
            received_at,
        })
    }
}

pub(super) fn clean_text(field: &'static str, raw: &str) -> Result<String, DomainError> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err(DomainError::InvalidField {
            field,
            reason: "no puede estar vacío".into(),
        });
    }
    if trimmed.chars().count() > MAX_ID_LEN {
        return Err(DomainError::InvalidField {
            field,
            reason: format!("máximo {MAX_ID_LEN} caracteres"),
        });
    }
    Ok(trimmed.to_string())
}

/// Resultado de registrar una vuelta: la idempotencia se hace explícita.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RegisterOutcome {
    /// Primera vez que se ve este id: se guardó.
    Created(Lap),
    /// Reintento de un envío ya guardado (mismo id, mismos datos): no se duplica.
    AlreadyExists(Lap),
}

/// Estado de cada vuelta dentro de un lote de sincronización.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BatchItemOutcome {
    Accepted,
    Duplicate,
    Rejected,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BatchItemResult {
    pub id: Uuid,
    pub status: BatchItemOutcome,
    /// Motivo del rechazo, para que el móvil se lo muestre al jugador.
    pub reason: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LeaderboardEntry {
    pub position: usize,
    pub driver_id: String,
    pub driver_name: String,
    pub best_lap_ms: i64,
    pub best_lap_id: Uuid,
    pub points: u32,
    /// Diferencia con el líder (0 para el líder).
    pub gap_ms: i64,
    pub laps_count: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Leaderboard {
    pub track_id: String,
    /// Hora del servidor al calcular: el móvil la guarda y la reenvía como `updated_after`.
    pub server_time: DateTime<Utc>,
    /// `false` si nada cambió desde `updated_after` (entonces `entries` va vacío).
    pub changed: bool,
    pub entries: Vec<LeaderboardEntry>,
}
