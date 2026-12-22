//! Pruebas unitarias de la capa de negocio. Corren con `cargo test` usando el
//! repositorio en memoria: no hace falta PostgreSQL ni Docker.

use std::sync::Arc;

use chrono::{DateTime, Duration, TimeZone, Utc};
use uuid::Uuid;

use super::{
    in_memory_repository::InMemoryRaceRepository, points_for_position, BatchItemOutcome,
    DomainError, InsertResult, Lap, NewLap, RaceRepository, RaceService, RegisterOutcome,
    RepositoryError, F1_POINTS, MAX_BATCH_SIZE, MIN_LAP_MS,
};

fn fixed_now() -> DateTime<Utc> {
    Utc.with_ymd_and_hms(2026, 12, 21, 12, 0, 0).unwrap()
}

fn service() -> RaceService<InMemoryRaceRepository> {
    RaceService::with_clock(InMemoryRaceRepository::new(), fixed_now)
}

fn new_lap(driver: &str, track: &str, lap_ms: i64) -> NewLap {
    NewLap {
        id: Uuid::new_v4(),
        driver_id: driver.to_string(),
        driver_name: format!("Piloto {driver}"),
        track_id: track.to_string(),
        lap_ms,
        recorded_at: fixed_now() - Duration::minutes(1),
    }
}

// ---------- Puntos F1 ----------

#[test]
fn points_follow_f1_table_for_top_ten() {
    let expected = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1];
    for (index, points) in expected.iter().enumerate() {
        assert_eq!(points_for_position(index + 1), *points);
    }
    assert_eq!(F1_POINTS, expected);
}

#[test]
fn positions_outside_top_ten_and_zero_score_nothing() {
    assert_eq!(points_for_position(0), 0);
    assert_eq!(points_for_position(11), 0);
    assert_eq!(points_for_position(100), 0);
}

// ---------- Invariante: tiempo mínimo ----------

#[tokio::test]
async fn rejects_lap_at_or_below_minimum() {
    let svc = service();
    for lap_ms in [0, 1_000, MIN_LAP_MS] {
        let err = svc
            .register_lap(new_lap("d01", "monza", lap_ms))
            .await
            .unwrap_err();
        assert!(matches!(err, DomainError::InvalidLapTime { got, .. } if got == lap_ms));
    }
}

#[tokio::test]
async fn accepts_lap_just_above_minimum() {
    let svc = service();
    let outcome = svc
        .register_lap(new_lap("d01", "monza", MIN_LAP_MS + 1))
        .await
        .unwrap();
    assert!(matches!(outcome, RegisterOutcome::Created(_)));
}

#[tokio::test]
async fn rejects_absurdly_long_lap() {
    let svc = service();
    let err = svc
        .register_lap(new_lap("d01", "monza", 3_600_000))
        .await
        .unwrap_err();
    assert!(matches!(err, DomainError::InvalidLapTime { .. }));
}

#[tokio::test]
async fn rejects_blank_ids_and_nil_uuid() {
    let svc = service();
    let err = svc
        .register_lap(new_lap("   ", "monza", 80_000))
        .await
        .unwrap_err();
    assert!(matches!(
        err,
        DomainError::InvalidField {
            field: "driver_id",
            ..
        }
    ));

    let mut nil = new_lap("d01", "monza", 80_000);
    nil.id = Uuid::nil();
    let err = svc.register_lap(nil).await.unwrap_err();
    assert!(matches!(err, DomainError::InvalidField { field: "id", .. }));
}

#[tokio::test]
async fn rejects_too_long_track_id() {
    let svc = service();
    let err = svc
        .register_lap(new_lap("d01", &"x".repeat(65), 80_000))
        .await
        .unwrap_err();
    assert!(matches!(
        err,
        DomainError::InvalidField {
            field: "track_id",
            ..
        }
    ));
}

// ---------- Invariante: idempotencia por UUID ----------

#[tokio::test]
async fn same_uuid_twice_is_idempotent_and_not_duplicated() {
    let svc = service();
    let lap = new_lap("d01", "monza", 81_000);

    let first = svc.register_lap(lap.clone()).await.unwrap();
    let second = svc.register_lap(lap).await.unwrap();

    assert!(matches!(first, RegisterOutcome::Created(_)));
    assert!(matches!(second, RegisterOutcome::AlreadyExists(_)));
    let board = svc.leaderboard("monza", None).await.unwrap();
    assert_eq!(board.entries.len(), 1);
    assert_eq!(board.entries[0].laps_count, 1);
}

#[tokio::test]
async fn same_uuid_with_different_data_is_a_conflict() {
    let svc = service();
    let lap = new_lap("d01", "monza", 81_000);
    svc.register_lap(lap.clone()).await.unwrap();

    let tampered = NewLap {
        lap_ms: 70_000,
        ..lap.clone()
    };
    let err = svc.register_lap(tampered).await.unwrap_err();
    assert_eq!(err, DomainError::IdConflict(lap.id));
}

// ---------- Lote de sincronización ----------

#[tokio::test]
async fn batch_reports_each_lap_independently() {
    let svc = service();
    let good = new_lap("d01", "monza", 82_000);
    let cheat = new_lap("d02", "monza", 12_000);
    let already = new_lap("d03", "monza", 83_000);
    svc.register_lap(already.clone()).await.unwrap();

    let results = svc
        .sync_batch(vec![good.clone(), cheat.clone(), already.clone()])
        .await
        .unwrap();

    let status_of = |id: Uuid| results.iter().find(|r| r.id == id).unwrap();
    assert_eq!(status_of(good.id).status, BatchItemOutcome::Accepted);
    assert_eq!(status_of(cheat.id).status, BatchItemOutcome::Rejected);
    assert!(status_of(cheat.id)
        .reason
        .as_deref()
        .unwrap()
        .contains("lap_ms"));
    assert_eq!(status_of(already.id).status, BatchItemOutcome::Duplicate);
}

#[tokio::test]
async fn batch_with_repeated_uuid_inside_stores_it_once() {
    let svc = service();
    let lap = new_lap("d01", "monza", 82_000);
    let results = svc.sync_batch(vec![lap.clone(), lap]).await.unwrap();
    assert_eq!(results[0].status, BatchItemOutcome::Accepted);
    assert_eq!(results[1].status, BatchItemOutcome::Duplicate);
}

#[tokio::test]
async fn batch_over_limit_is_refused() {
    let svc = service();
    let laps = (0..=MAX_BATCH_SIZE)
        .map(|_| new_lap("d01", "monza", 90_000))
        .collect();
    let err = svc.sync_batch(laps).await.unwrap_err();
    assert!(matches!(err, DomainError::BatchTooLarge { .. }));
}

#[tokio::test]
async fn batch_aborts_when_repository_fails_so_client_keeps_pending() {
    let repo = Arc::new(InMemoryRaceRepository::new());
    repo.set_failing(true);
    let svc = RaceService::with_clock(SharedRepo(repo.clone()), fixed_now);

    let err = svc
        .sync_batch(vec![new_lap("d01", "monza", 85_000)])
        .await
        .unwrap_err();
    assert!(matches!(err, DomainError::Repository(_)));
    repo.set_failing(false);
    assert_eq!(repo.count(), 0);
}

// ---------- Clasificación ----------

#[tokio::test]
async fn leaderboard_uses_best_lap_per_driver_sorted_with_points_and_gaps() {
    let svc = service();
    for (driver, ms) in [
        ("d01", 81_500),
        ("d01", 80_100),
        ("d02", 80_000),
        ("d03", 82_000),
    ] {
        svc.register_lap(new_lap(driver, "monza", ms))
            .await
            .unwrap();
    }
    svc.register_lap(new_lap("d04", "spa", 70_000))
        .await
        .unwrap(); // otro circuito

    let board = svc.leaderboard("monza", None).await.unwrap();
    let order: Vec<_> = board.entries.iter().map(|e| e.driver_id.as_str()).collect();
    assert_eq!(order, ["d02", "d01", "d03"]);
    let points: Vec<_> = board.entries.iter().map(|e| e.points).collect();
    assert_eq!(points, [25, 18, 15]);
    let gaps: Vec<_> = board.entries.iter().map(|e| e.gap_ms).collect();
    assert_eq!(gaps, [0, 100, 2_000]);
    assert_eq!(board.entries[1].laps_count, 2);
    assert!(board.changed);
}

#[tokio::test]
async fn leaderboard_only_scores_top_ten() {
    let svc = service();
    for i in 0..12 {
        svc.register_lap(new_lap(&format!("d{i:02}"), "monza", 80_000 + i * 10))
            .await
            .unwrap();
    }
    let board = svc.leaderboard("monza", None).await.unwrap();
    assert_eq!(board.entries.len(), 12);
    assert_eq!(board.entries[9].points, 1);
    assert_eq!(board.entries[10].points, 0);
    assert_eq!(board.entries[11].points, 0);
}

#[tokio::test]
async fn leaderboard_reports_unchanged_when_nothing_new_arrived() {
    let svc = service();
    svc.register_lap(new_lap("d01", "monza", 81_000))
        .await
        .unwrap();

    // Las vueltas se recibieron en fixed_now(); preguntamos por cambios mucho después.
    let later = fixed_now() + Duration::minutes(10);
    let board = svc.leaderboard("monza", Some(later)).await.unwrap();
    assert!(!board.changed);
    assert!(board.entries.is_empty());
}

#[tokio::test]
async fn leaderboard_returns_full_table_when_track_changed() {
    let svc = service();
    svc.register_lap(new_lap("d01", "monza", 81_000))
        .await
        .unwrap();
    svc.register_lap(new_lap("d02", "monza", 80_000))
        .await
        .unwrap();

    let earlier = fixed_now() - Duration::minutes(10);
    let board = svc.leaderboard("monza", Some(earlier)).await.unwrap();
    assert!(board.changed);
    assert_eq!(board.entries.len(), 2);
}

#[tokio::test]
async fn leaderboard_overlap_window_catches_borderline_laps() {
    let svc = service();
    svc.register_lap(new_lap("d01", "monza", 81_000))
        .await
        .unwrap();
    // 2 s después de recibirse: dentro del margen de solapamiento de 5 s.
    let board = svc
        .leaderboard("monza", Some(fixed_now() + Duration::seconds(2)))
        .await
        .unwrap();
    assert!(board.changed);
}

#[tokio::test]
async fn leaderboard_for_empty_track_is_empty() {
    let board = service().leaderboard("imola", None).await.unwrap();
    assert!(board.entries.is_empty());
    assert_eq!(board.server_time, fixed_now());
}

#[tokio::test]
async fn leaderboard_requires_track_id() {
    let err = service().leaderboard("  ", None).await.unwrap_err();
    assert!(matches!(
        err,
        DomainError::InvalidField {
            field: "track_id",
            ..
        }
    ));
}

/// Envoltorio para compartir el repositorio en memoria entre el test y el servicio.
struct SharedRepo(Arc<InMemoryRaceRepository>);

impl RaceRepository for SharedRepo {
    async fn insert_if_absent(&self, lap: &Lap) -> Result<InsertResult, RepositoryError> {
        self.0.insert_if_absent(lap).await
    }
    async fn laps_for_track(&self, track_id: &str) -> Result<Vec<Lap>, RepositoryError> {
        self.0.laps_for_track(track_id).await
    }
    async fn track_changed_since(
        &self,
        track_id: &str,
        since: DateTime<Utc>,
    ) -> Result<bool, RepositoryError> {
        self.0.track_changed_since(track_id, since).await
    }
}
