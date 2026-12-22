//! Handlers HTTP: finos a propósito. Extraen, delegan en `RaceService` y responden.

use axum::{
    extract::{Query, State},
    http::StatusCode,
    Json,
};

use crate::business::{NewLap, RaceRepository, RegisterOutcome};

use super::{
    dto::{
        LapRequest, LapResponse, LeaderboardQuery, LeaderboardResponse, SyncBatchRequest,
        SyncBatchResponse,
    },
    error::ApiError,
    AppState,
};

pub async fn health() -> &'static str {
    "ok"
}

/// `POST /laps` — idempotente: 201 la primera vez, 200 en reintentos con el mismo id.
pub async fn post_lap<R: RaceRepository>(
    State(service): State<AppState<R>>,
    Json(request): Json<LapRequest>,
) -> Result<(StatusCode, Json<LapResponse>), ApiError> {
    let (status, body) = match service.register_lap(NewLap::from(request)).await? {
        RegisterOutcome::Created(lap) => (StatusCode::CREATED, LapResponse::from_lap(lap, false)),
        RegisterOutcome::AlreadyExists(lap) => (StatusCode::OK, LapResponse::from_lap(lap, true)),
    };
    Ok((status, Json(body)))
}

/// `POST /sync/batch` — 200 con el estado de cada vuelta (accepted/duplicate/rejected).
pub async fn post_sync_batch<R: RaceRepository>(
    State(service): State<AppState<R>>,
    Json(request): Json<SyncBatchRequest>,
) -> Result<Json<SyncBatchResponse>, ApiError> {
    let laps = request.laps.into_iter().map(NewLap::from).collect();
    let results = service.sync_batch(laps).await?;
    Ok(Json(SyncBatchResponse::from_results(results)))
}

/// `GET /leaderboard?track_id=monza&updated_after=2026-12-21T15:00:00Z`
pub async fn get_leaderboard<R: RaceRepository>(
    State(service): State<AppState<R>>,
    Query(query): Query<LeaderboardQuery>,
) -> Result<Json<LeaderboardResponse>, ApiError> {
    let board = service
        .leaderboard(&query.track_id, query.updated_after)
        .await?;
    Ok(Json(board.into()))
}
