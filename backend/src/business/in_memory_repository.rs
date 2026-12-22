//! Repositorio en memoria SOLO para tests de negocio.
//! Demuestra que las reglas no dependen de PostgreSQL: el mismo `RaceService`
//! funciona con un `HashMap`. Permite además simular una base de datos caída.

use std::{
    collections::HashMap,
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex,
    },
};

use chrono::{DateTime, Utc};
use uuid::Uuid;

use super::{
    errors::RepositoryError,
    model::Lap,
    repository::{InsertResult, RaceRepository},
};

#[derive(Default)]
pub struct InMemoryRaceRepository {
    laps: Mutex<HashMap<Uuid, Lap>>,
    fail: AtomicBool,
}

impl InMemoryRaceRepository {
    pub fn new() -> Self {
        Self::default()
    }

    /// Hace que todas las operaciones siguientes fallen (BD "caída").
    pub fn set_failing(&self, failing: bool) {
        self.fail.store(failing, Ordering::SeqCst);
    }

    pub fn count(&self) -> usize {
        self.laps.lock().expect("mutex envenenado").len()
    }

    fn check_available(&self) -> Result<(), RepositoryError> {
        if self.fail.load(Ordering::SeqCst) {
            return Err(RepositoryError("base de datos no disponible".into()));
        }
        Ok(())
    }
}

impl RaceRepository for InMemoryRaceRepository {
    async fn insert_if_absent(&self, lap: &Lap) -> Result<InsertResult, RepositoryError> {
        self.check_available()?;
        let mut laps = self.laps.lock().expect("mutex envenenado");
        if let Some(existing) = laps.get(&lap.id) {
            return Ok(InsertResult::AlreadyPresent(existing.clone()));
        }
        laps.insert(lap.id, lap.clone());
        Ok(InsertResult::Inserted)
    }

    async fn laps_for_track(&self, track_id: &str) -> Result<Vec<Lap>, RepositoryError> {
        self.check_available()?;
        let laps = self.laps.lock().expect("mutex envenenado");
        Ok(laps
            .values()
            .filter(|lap| lap.track_id == track_id)
            .cloned()
            .collect())
    }

    async fn track_changed_since(
        &self,
        track_id: &str,
        since: DateTime<Utc>,
    ) -> Result<bool, RepositoryError> {
        self.check_available()?;
        let laps = self.laps.lock().expect("mutex envenenado");
        Ok(laps
            .values()
            .any(|lap| lap.track_id == track_id && lap.received_at > since))
    }
}
