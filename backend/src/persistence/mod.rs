//! CAPA DE PERSISTENCIA.
//!
//! Único lugar del proyecto que conoce SQL y `sqlx`. Implementa el puerto
//! `business::RaceRepository`, así que depende de negocio (y no al revés).
//! Aquí NO hay reglas del juego: no se valida el tiempo mínimo ni se calculan
//! puntos; solo se guarda y se lee de forma segura (consultas parametrizadas)
//! y atómica (`ON CONFLICT DO NOTHING`).

mod pg_repository;

pub use pg_repository::PgRaceRepository;
