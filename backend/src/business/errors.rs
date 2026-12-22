//! Errores de dominio. Se expresan en lenguaje del negocio ("vuelta demasiado
//! rápida"), no en códigos HTTP: decidir que eso es un 422 es trabajo de la capa
//! de presentación.

use thiserror::Error;
use uuid::Uuid;

/// Fallo técnico del almacenamiento, descrito sin exponer el driver concreto
/// (la persistencia convierte `sqlx::Error` en esto).
#[derive(Debug, Error, Clone, PartialEq, Eq)]
#[error("error de repositorio: {0}")]
pub struct RepositoryError(pub String);

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum DomainError {
    #[error("lap_ms={got} no es válido: debe ser mayor que {min} ms y como máximo {max} ms")]
    InvalidLapTime { got: i64, min: i64, max: i64 },

    #[error("campo inválido '{field}': {reason}")]
    InvalidField { field: &'static str, reason: String },

    #[error("el id {0} ya existe con datos distintos")]
    IdConflict(Uuid),

    #[error("el lote tiene {got} vueltas; el máximo es {max}")]
    BatchTooLarge { got: usize, max: usize },

    #[error(transparent)]
    Repository(#[from] RepositoryError),
}
