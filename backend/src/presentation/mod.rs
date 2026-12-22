//! CAPA DE PRESENTACIÓN (HTTP con axum).
//!
//! Responsabilidades, y solo estas:
//! * deserializar JSON / query strings a DTOs y convertirlos a tipos de negocio;
//! * llamar al caso de uso de `RaceService`;
//! * traducir el resultado a códigos HTTP (201 vs 200 para idempotencia, 409, 422...).
//!
//! No contiene reglas del juego: si mañana se añade gRPC, se reutiliza `RaceService`
//! tal cual y las invariantes siguen siendo las mismas.

mod dto;
mod error;
mod handlers;

use std::sync::Arc;

use axum::{
    routing::{get, post},
    Router,
};
use tower_http::{cors::CorsLayer, trace::TraceLayer};

use crate::business::{RaceRepository, RaceService};

pub use dto::{
    BatchItemDto, LapRequest, LapResponse, LeaderboardEntryDto, LeaderboardQuery,
    LeaderboardResponse, SyncBatchRequest, SyncBatchResponse,
};

/// Estado compartido por los handlers: el servicio de negocio, genérico sobre el repositorio.
pub type AppState<R> = Arc<RaceService<R>>;

pub fn build_router<R: RaceRepository>(service: AppState<R>) -> Router {
    Router::new()
        .route("/health", get(handlers::health))
        .route("/laps", post(handlers::post_lap::<R>))
        .route("/sync/batch", post(handlers::post_sync_batch::<R>))
        .route("/leaderboard", get(handlers::get_leaderboard::<R>))
        .layer(TraceLayer::new_for_http())
        // CORS abierto pensado para desarrollo local; restringir orígenes en producción.
        .layer(CorsLayer::permissive())
        .with_state(service)
}
