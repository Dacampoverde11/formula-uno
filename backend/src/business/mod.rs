//! CAPA DE NEGOCIO.
//!
//! Regla de oro: este módulo NO importa `axum` ni `sqlx`. Solo depende de tipos
//! de datos puros (`uuid`, `chrono`, `thiserror`). Ni siquiera `serde`: el
//! formato JSON es asunto de la capa de presentación (sus DTOs). Por eso:
//! * las invariantes (tiempo mínimo, no duplicar ids) son las mismas sin importar
//!   si la vuelta llega por `POST /laps`, por `POST /sync/batch` o por un test;
//! * se puede cambiar PostgreSQL por otro almacenamiento sin tocar una sola regla;
//! * los tests corren con un repositorio en memoria, sin levantar la base de datos.

mod errors;
mod model;
mod points;
mod repository;
mod service;
mod standings;

#[cfg(test)]
mod in_memory_repository;
#[cfg(test)]
mod tests;

pub use errors::{DomainError, RepositoryError};
pub use model::{
    BatchItemOutcome, BatchItemResult, Lap, Leaderboard, LeaderboardEntry, NewLap, RegisterOutcome,
    MAX_BATCH_SIZE, MAX_ID_LEN, MAX_LAP_MS, MIN_LAP_MS,
};
pub use points::{points_for_position, F1_POINTS};
pub use repository::{InsertResult, RaceRepository};
pub use service::RaceService;
