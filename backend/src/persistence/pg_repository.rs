//! `PgRaceRepository`: implementación PostgreSQL del puerto `RaceRepository`.

use chrono::{DateTime, Utc};
use sqlx::{FromRow, PgPool};
use uuid::Uuid;

use crate::business::{InsertResult, Lap, RaceRepository, RepositoryError};

const SELECT_LAP: &str =
    "SELECT id, driver_id, driver_name, track_id, lap_ms, recorded_at, received_at FROM laps";

#[derive(Clone)]
pub struct PgRaceRepository {
    pool: PgPool,
}

impl PgRaceRepository {
    pub fn new(pool: PgPool) -> Self {
        Self { pool }
    }
}

/// Fila tal como la devuelve PostgreSQL. El `FromRow` vive aquí y no en el
/// modelo de negocio, para que `business::Lap` no dependa de `sqlx`.
#[derive(FromRow)]
struct LapRow {
    id: Uuid,
    driver_id: String,
    driver_name: String,
    track_id: String,
    lap_ms: i64,
    recorded_at: DateTime<Utc>,
    received_at: DateTime<Utc>,
}

impl From<LapRow> for Lap {
    fn from(row: LapRow) -> Self {
        Lap {
            id: row.id,
            driver_id: row.driver_id,
            driver_name: row.driver_name,
            track_id: row.track_id,
            lap_ms: row.lap_ms,
            recorded_at: row.recorded_at,
            received_at: row.received_at,
        }
    }
}

/// Traduce el error del driver a un error neutro. El detalle se registra en el
/// log del servidor; nunca viaja al cliente.
fn db_error(context: &'static str) -> impl FnOnce(sqlx::Error) -> RepositoryError {
    move |err| {
        tracing::error!(error = %err, "{context}");
        RepositoryError(context.to_string())
    }
}

impl RaceRepository for PgRaceRepository {
    async fn insert_if_absent(&self, lap: &Lap) -> Result<InsertResult, RepositoryError> {
        // Atómico: si dos peticiones con el mismo UUID llegan a la vez, la PK
        // garantiza que solo una inserta; la otra ve rows_affected = 0.
        let inserted = sqlx::query(
            "INSERT INTO laps (id, driver_id, driver_name, track_id, lap_ms, recorded_at, received_at)
             VALUES ($1, $2, $3, $4, $5, $6, $7)
             ON CONFLICT (id) DO NOTHING",
        )
        .bind(lap.id)
        .bind(&lap.driver_id)
        .bind(&lap.driver_name)
        .bind(&lap.track_id)
        .bind(lap.lap_ms)
        .bind(lap.recorded_at)
        .bind(lap.received_at)
        .execute(&self.pool)
        .await
        .map_err(db_error("no se pudo insertar la vuelta"))?
        .rows_affected();

        if inserted == 1 {
            return Ok(InsertResult::Inserted);
        }

        let existing: LapRow = sqlx::query_as(&format!("{SELECT_LAP} WHERE id = $1"))
            .bind(lap.id)
            .fetch_one(&self.pool)
            .await
            .map_err(db_error("no se pudo leer la vuelta existente"))?;
        Ok(InsertResult::AlreadyPresent(existing.into()))
    }

    async fn laps_for_track(&self, track_id: &str) -> Result<Vec<Lap>, RepositoryError> {
        // Se devuelven las vueltas y negocio decide cuál es la "mejor" y los puntos.
        // Con millones de filas convendría un método que traiga ya la mejor por
        // piloto (DISTINCT ON); para un proyecto base se prioriza la claridad.
        let rows: Vec<LapRow> = sqlx::query_as(&format!(
            "{SELECT_LAP} WHERE track_id = $1 ORDER BY lap_ms ASC"
        ))
        .bind(track_id)
        .fetch_all(&self.pool)
        .await
        .map_err(db_error("no se pudieron leer las vueltas del circuito"))?;
        Ok(rows.into_iter().map(Lap::from).collect())
    }

    async fn track_changed_since(
        &self,
        track_id: &str,
        since: DateTime<Utc>,
    ) -> Result<bool, RepositoryError> {
        sqlx::query_scalar(
            "SELECT EXISTS (SELECT 1 FROM laps WHERE track_id = $1 AND received_at > $2)",
        )
        .bind(track_id)
        .bind(since)
        .fetch_one(&self.pool)
        .await
        .map_err(db_error("no se pudo consultar cambios del circuito"))
    }
}
