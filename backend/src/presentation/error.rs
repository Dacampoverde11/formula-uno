//! Traducción de errores de dominio a HTTP. Es la ÚNICA tabla que relaciona
//! "regla violada" con "código de estado": negocio no sabe qué es un 422.

use axum::{
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::Serialize;

use crate::business::DomainError;

#[derive(Serialize)]
struct ErrorBody {
    error: &'static str,
    message: String,
}

pub struct ApiError(pub DomainError);

impl From<DomainError> for ApiError {
    fn from(err: DomainError) -> Self {
        Self(err)
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let (status, code, message) = match &self.0 {
            DomainError::InvalidLapTime { .. } => (
                StatusCode::UNPROCESSABLE_ENTITY,
                "invalid_lap_time",
                self.0.to_string(),
            ),
            DomainError::InvalidField { .. } => (
                StatusCode::UNPROCESSABLE_ENTITY,
                "invalid_field",
                self.0.to_string(),
            ),
            DomainError::BatchTooLarge { .. } => (
                StatusCode::PAYLOAD_TOO_LARGE,
                "batch_too_large",
                self.0.to_string(),
            ),
            DomainError::IdConflict(_) => (StatusCode::CONFLICT, "id_conflict", self.0.to_string()),
            DomainError::Repository(err) => {
                // El detalle ya se registró en persistencia; al cliente, mensaje genérico.
                tracing::error!(error = %err, "fallo de infraestructura");
                (
                    StatusCode::SERVICE_UNAVAILABLE,
                    "storage_unavailable",
                    "almacenamiento no disponible, reintente más tarde".to_string(),
                )
            }
        };
        (
            status,
            Json(ErrorBody {
                error: code,
                message,
            }),
        )
            .into_response()
    }
}
