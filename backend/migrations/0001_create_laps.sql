-- Tabla de vueltas. El id lo genera el móvil (UUID v4) y es la clave de idempotencia:
-- la PRIMARY KEY es la red de seguridad física contra duplicados.
--
-- Nota de capas: el mínimo de 40 000 ms NO se repite aquí como CHECK. Es una regla
-- del juego y vive en business/. La BD solo garantiza integridad básica (lap_ms > 0).
CREATE TABLE IF NOT EXISTS laps (
    id           UUID        PRIMARY KEY,
    driver_id    TEXT        NOT NULL,
    driver_name  TEXT        NOT NULL,
    track_id     TEXT        NOT NULL,
    lap_ms       BIGINT      NOT NULL CHECK (lap_ms > 0),
    recorded_at  TIMESTAMPTZ NOT NULL,
    received_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Clasificación por circuito.
CREATE INDEX IF NOT EXISTS idx_laps_track_lap_ms ON laps (track_id, lap_ms);
-- Consultas incrementales "updated_after".
CREATE INDEX IF NOT EXISTS idx_laps_track_received ON laps (track_id, received_at);
