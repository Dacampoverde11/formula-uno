//! Formula Uno — backend en arquitectura de 3 capas.
//!
//! Dirección de dependencias (siempre hacia adentro):
//!
//! ```text
//! presentation (axum)  ──►  business (reglas puras)  ◄──  persistence (sqlx)
//! ```
//!
//! * `business` no conoce HTTP ni SQL: define el modelo, las invariantes y el
//!   trait `RaceRepository` que la persistencia debe cumplir (inversión de
//!   dependencias). Así las reglas se prueban con `cargo test` sin PostgreSQL.
//! * `persistence` implementa ese trait con PostgreSQL.
//! * `presentation` traduce HTTP <-> casos de uso y errores de dominio <-> códigos HTTP.
//!
//! `main.rs` es el único sitio que conoce las tres capas a la vez (composition root).

pub mod business;
pub mod persistence;
pub mod presentation;
