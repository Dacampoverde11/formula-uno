//! Composition root: el único lugar donde se conectan las tres capas.
//! Aquí se elige la implementación concreta del repositorio (PostgreSQL) y se
//! inyecta en el servicio de negocio, que a su vez se entrega a la capa HTTP.

use std::{net::SocketAddr, sync::Arc};

use formula_uno_backend::{
    business::RaceService, persistence::PgRaceRepository, presentation::build_router,
};
use sqlx::postgres::PgPoolOptions;
use tracing_subscriber::EnvFilter;

const DEFAULT_BIND_ADDR: &str = "0.0.0.0:8080";
const MAX_DB_CONNECTIONS: u32 = 10;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .init();

    // Los secretos (credenciales de BD) llegan por variable de entorno, nunca en el código.
    let database_url =
        std::env::var("DATABASE_URL").map_err(|_| "Falta la variable de entorno DATABASE_URL")?;
    let bind_addr: SocketAddr = std::env::var("BIND_ADDR")
        .unwrap_or_else(|_| DEFAULT_BIND_ADDR.to_string())
        .parse()?;

    let pool = PgPoolOptions::new()
        .max_connections(MAX_DB_CONNECTIONS)
        .connect(&database_url)
        .await?;

    // Las migraciones se embeben en el binario en tiempo de compilación.
    sqlx::migrate!("./migrations").run(&pool).await?;

    let repository = PgRaceRepository::new(pool);
    let service = Arc::new(RaceService::new(repository));
    let app = build_router(service);

    tracing::info!("Formula Uno API escuchando en {bind_addr}");
    let listener = tokio::net::TcpListener::bind(bind_addr).await?;
    axum::serve(listener, app)
        .with_graceful_shutdown(shutdown_signal())
        .await?;
    Ok(())
}

async fn shutdown_signal() {
    if let Err(err) = tokio::signal::ctrl_c().await {
        tracing::error!("No se pudo escuchar Ctrl+C: {err}");
    }
}
