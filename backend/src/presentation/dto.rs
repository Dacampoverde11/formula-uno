//! DTOs: el contrato JSON con el móvil. Se separan del modelo de negocio para que
//! cambiar el formato de la API (nombres, versiones) no obligue a tocar las reglas,
//! y viceversa.

use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::business::{
    BatchItemOutcome, BatchItemResult, Lap, Leaderboard, LeaderboardEntry, NewLap,
};

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct LapRequest {
    pub id: Uuid,
    pub driver_id: String,
    pub driver_name: String,
    pub track_id: String,
    pub lap_ms: i64,
    pub recorded_at: DateTime<Utc>,
}

impl From<LapRequest> for NewLap {
    fn from(req: LapRequest) -> Self {
        NewLap {
            id: req.id,
            driver_id: req.driver_id,
            driver_name: req.driver_name,
            track_id: req.track_id,
            lap_ms: req.lap_ms,
            recorded_at: req.recorded_at,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LapResponse {
    pub id: Uuid,
    pub driver_id: String,
    pub driver_name: String,
    pub track_id: String,
    pub lap_ms: i64,
    pub recorded_at: DateTime<Utc>,
    pub received_at: DateTime<Utc>,
    /// `true` si era un reintento de una vuelta ya guardada.
    pub duplicate: bool,
}

impl LapResponse {
    pub fn from_lap(lap: Lap, duplicate: bool) -> Self {
        Self {
            id: lap.id,
            driver_id: lap.driver_id,
            driver_name: lap.driver_name,
            track_id: lap.track_id,
            lap_ms: lap.lap_ms,
            recorded_at: lap.recorded_at,
            received_at: lap.received_at,
            duplicate,
        }
    }
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct SyncBatchRequest {
    pub laps: Vec<LapRequest>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BatchItemDto {
    pub id: Uuid,
    /// "accepted" | "duplicate" | "rejected"
    pub status: String,
    pub reason: Option<String>,
}

impl From<BatchItemResult> for BatchItemDto {
    fn from(item: BatchItemResult) -> Self {
        let status = match item.status {
            BatchItemOutcome::Accepted => "accepted",
            BatchItemOutcome::Duplicate => "duplicate",
            BatchItemOutcome::Rejected => "rejected",
        };
        Self {
            id: item.id,
            status: status.to_string(),
            reason: item.reason,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SyncBatchResponse {
    pub results: Vec<BatchItemDto>,
    pub accepted: usize,
    pub duplicates: usize,
    pub rejected: usize,
}

impl SyncBatchResponse {
    pub fn from_results(results: Vec<BatchItemResult>) -> Self {
        let count =
            |wanted: BatchItemOutcome| results.iter().filter(|r| r.status == wanted).count();
        let accepted = count(BatchItemOutcome::Accepted);
        let duplicates = count(BatchItemOutcome::Duplicate);
        let rejected = count(BatchItemOutcome::Rejected);
        Self {
            results: results.into_iter().map(BatchItemDto::from).collect(),
            accepted,
            duplicates,
            rejected,
        }
    }
}

#[derive(Debug, Clone, Deserialize)]
pub struct LeaderboardQuery {
    pub track_id: String,
    /// RFC 3339, p. ej. `2026-12-21T15:00:00Z`.
    pub updated_after: Option<DateTime<Utc>>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LeaderboardEntryDto {
    pub position: usize,
    pub driver_id: String,
    pub driver_name: String,
    pub best_lap_ms: i64,
    pub best_lap_id: Uuid,
    pub points: u32,
    pub gap_ms: i64,
    pub laps_count: usize,
}

impl From<LeaderboardEntry> for LeaderboardEntryDto {
    fn from(e: LeaderboardEntry) -> Self {
        Self {
            position: e.position,
            driver_id: e.driver_id,
            driver_name: e.driver_name,
            best_lap_ms: e.best_lap_ms,
            best_lap_id: e.best_lap_id,
            points: e.points,
            gap_ms: e.gap_ms,
            laps_count: e.laps_count,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LeaderboardResponse {
    pub track_id: String,
    pub server_time: DateTime<Utc>,
    pub changed: bool,
    pub entries: Vec<LeaderboardEntryDto>,
}

impl From<Leaderboard> for LeaderboardResponse {
    fn from(board: Leaderboard) -> Self {
        Self {
            track_id: board.track_id,
            server_time: board.server_time,
            changed: board.changed,
            entries: board.entries.into_iter().map(Into::into).collect(),
        }
    }
}
