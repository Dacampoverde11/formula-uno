//! `RaceService`: los casos de uso del juego.
//!
//! Orquesta las invariantes del modelo y el puerto `RaceRepository`. No sabe
//! si lo llama un handler HTTP, un lote de sincronización o un test, ni si
//! detrás hay PostgreSQL o un `HashMap`. Es genérico sobre `R` (despacho estático):
//! sin `Box<dyn>` ni `async_trait`.

use chrono::{DateTime, Duration, Utc};
use uuid::Uuid;

use super::{
    errors::DomainError,
    model::{
        clean_text, BatchItemOutcome, BatchItemResult, Leaderboard, NewLap, RegisterOutcome,
        MAX_BATCH_SIZE,
    },
    repository::{InsertResult, RaceRepository},
    standings::compute_standings,
};

/// Margen de solapamiento para `updated_after`. Una vuelta puede recibir su
/// `received_at` justo antes de que se calcule la clasificación pero hacerse
/// visible (commit) justo después; restando este margen nunca se pierde un cambio.
/// El coste es, a lo sumo, reenviar una clasificación que el móvil ya tenía.
pub const SYNC_OVERLAP_SECS: i64 = 5;

type Clock = fn() -> DateTime<Utc>;

pub struct RaceService<R: RaceRepository> {
    repository: R,
    /// Reloj inyectable: en producción `Utc::now`, en tests un instante fijo.
    clock: Clock,
}

impl<R: RaceRepository> RaceService<R> {
    pub fn new(repository: R) -> Self {
        Self::with_clock(repository, Utc::now)
    }

    pub fn with_clock(repository: R, clock: Clock) -> Self {
        Self { repository, clock }
    }

    /// Registra una vuelta de forma IDEMPOTENTE por `id`:
    /// * id nuevo                            -> `Created`
    /// * mismo id y mismos datos (reintento) -> `AlreadyExists` (no se duplica)
    /// * mismo id con datos distintos        -> `DomainError::IdConflict`
    ///
    /// Esta regla vive aquí, y no en el handler, para que `POST /laps` y
    /// `POST /sync/batch` se comporten exactamente igual.
    pub async fn register_lap(&self, new_lap: NewLap) -> Result<RegisterOutcome, DomainError> {
        let lap = new_lap.validate((self.clock)())?;
        match self.repository.insert_if_absent(&lap).await? {
            InsertResult::Inserted => Ok(RegisterOutcome::Created(lap)),
            InsertResult::AlreadyPresent(existing) if existing.same_payload_as(&lap) => {
                Ok(RegisterOutcome::AlreadyExists(existing))
            }
            InsertResult::AlreadyPresent(existing) => Err(DomainError::IdConflict(existing.id)),
        }
    }

    /// Procesa un lote del móvil. Cada vuelta se evalúa por separado para que una
    /// vuelta tramposa no bloquee la sincronización de las demás.
    ///
    /// Un fallo de infraestructura (BD caída) sí aborta el lote completo: el móvil
    /// conserva todo como `pending` y reintenta; gracias a la idempotencia por
    /// UUID, reenviar las que sí entraron no las duplica.
    pub async fn sync_batch(&self, laps: Vec<NewLap>) -> Result<Vec<BatchItemResult>, DomainError> {
        if laps.len() > MAX_BATCH_SIZE {
            return Err(DomainError::BatchTooLarge {
                got: laps.len(),
                max: MAX_BATCH_SIZE,
            });
        }

        let mut results = Vec::with_capacity(laps.len());
        for new_lap in laps {
            let id = new_lap.id;
            let result = match self.register_lap(new_lap).await {
                Ok(RegisterOutcome::Created(_)) => item(id, BatchItemOutcome::Accepted, None),
                Ok(RegisterOutcome::AlreadyExists(_)) => {
                    item(id, BatchItemOutcome::Duplicate, None)
                }
                Err(DomainError::Repository(err)) => return Err(err.into()),
                Err(rule_violation) => item(
                    id,
                    BatchItemOutcome::Rejected,
                    Some(rule_violation.to_string()),
                ),
            };
            results.push(result);
        }
        Ok(results)
    }

    /// Clasificación de un circuito: mejor vuelta por piloto, ordenada, con puntos F1.
    ///
    /// Con `updated_after`, si no llegó ninguna vuelta nueva se responde
    /// `changed = false` sin filas. Si hubo cambios se devuelve la tabla COMPLETA:
    /// las posiciones y los puntos son relativos (una vuelta nueva puede mover a
    /// todos), así que mandar solo "filas cambiadas" dejaría al móvil incoherente.
    pub async fn leaderboard(
        &self,
        track_id: &str,
        updated_after: Option<DateTime<Utc>>,
    ) -> Result<Leaderboard, DomainError> {
        let track_id = clean_text("track_id", track_id)?;
        let server_time = (self.clock)();

        if let Some(since) = updated_after {
            let since_with_overlap = since - Duration::seconds(SYNC_OVERLAP_SECS);
            let changed = self
                .repository
                .track_changed_since(&track_id, since_with_overlap)
                .await?;
            if !changed {
                return Ok(Leaderboard {
                    track_id,
                    server_time,
                    changed: false,
                    entries: Vec::new(),
                });
            }
        }

        let laps = self.repository.laps_for_track(&track_id).await?;
        Ok(Leaderboard {
            track_id,
            server_time,
            changed: true,
            entries: compute_standings(&laps),
        })
    }
}

fn item(id: Uuid, status: BatchItemOutcome, reason: Option<String>) -> BatchItemResult {
    BatchItemResult { id, status, reason }
}
