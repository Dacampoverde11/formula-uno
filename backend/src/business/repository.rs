//! Puerto de persistencia. Negocio DEFINE el contrato; persistencia lo IMPLEMENTA.
//! Es inversión de dependencias: la capa de reglas no depende de PostgreSQL, es
//! PostgreSQL (vía `PgRaceRepository`) el que se adapta a lo que el negocio necesita.
//!
//! Se usan `async fn` nativos en traits (Rust 1.75+) con cota `Send` explícita,
//! para que los futuros puedan viajar entre hilos del runtime de axum.

use std::future::Future;

use chrono::{DateTime, Utc};

use super::{errors::RepositoryError, model::Lap};

/// Resultado de una inserción atómica "si no existe".
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum InsertResult {
    Inserted,
    /// Ya había una fila con ese id; se devuelve la existente para compararla.
    AlreadyPresent(Lap),
}

pub trait RaceRepository: Send + Sync + 'static {
    /// Inserta si el id no existe, de forma atómica (sin carrera entre
    /// "comprobar" e "insertar"). Nunca sobrescribe una vuelta existente.
    fn insert_if_absent(
        &self,
        lap: &Lap,
    ) -> impl Future<Output = Result<InsertResult, RepositoryError>> + Send;

    /// Todas las vueltas válidas de un circuito.
    fn laps_for_track(
        &self,
        track_id: &str,
    ) -> impl Future<Output = Result<Vec<Lap>, RepositoryError>> + Send;

    /// ¿Llegó alguna vuelta a este circuito después de `since`?
    fn track_changed_since(
        &self,
        track_id: &str,
        since: DateTime<Utc>,
    ) -> impl Future<Output = Result<bool, RepositoryError>> + Send;
}
