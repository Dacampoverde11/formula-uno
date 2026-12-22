# Formula Uno

Juego de telemetría y tiempos de vuelta estilo F1.
**Backend Rust en 3 capas** (axum + sqlx + PostgreSQL, en Docker Compose) y **app móvil Flutter offline-first** (sqflite) con un monoplaza 3D generado en Blender.

**[Informe técnico: funcionamiento, arquitectura y flujos](docs/INFORME.md)**

## Árbol

```text
trabajo f1/
├── docker-compose.yml              # PostgreSQL 16 + API
├── backend/
│   ├── Cargo.toml
│   ├── Dockerfile                  # multi-stage; corre `cargo test` al construir
│   ├── migrations/0001_create_laps.sql
│   └── src/
│       ├── main.rs                 # composition root: une las 3 capas
│       ├── lib.rs
│       ├── presentation/           # HTTP (axum): DTOs, handlers, error -> status
│       │   ├── mod.rs  dto.rs  handlers.rs  error.rs
│       ├── business/               # reglas puras (sin axum ni sqlx)
│       │   ├── model.rs            # NewLap -> validate() -> Lap  (invariantes)
│       │   ├── points.rs           # 25-18-15-12-10-8-6-4-2-1
│       │   ├── standings.rs        # mejor vuelta por piloto, orden, gap, puntos
│       │   ├── service.rs          # RaceService (idempotencia, lote, leaderboard)
│       │   ├── repository.rs       # trait RaceRepository (puerto)
│       │   ├── errors.rs
│       │   ├── in_memory_repository.rs   # solo tests
│       │   └── tests.rs                  # 20 tests, sin PostgreSQL
│       └── persistence/
│           └── pg_repository.rs    # PgRaceRepository (impl del trait)
└── mobile/
    ├── pubspec.yaml
    ├── blender/generate_f1_car.py  # crea assets/models/f1_car.glb por código
    ├── android/app/src/main/AndroidManifest.xml   # INTERNET + cleartext (dev)
    ├── lib/
    │   ├── main.dart  config.dart
    │   ├── domain/models.dart  domain/local_standings.dart
    │   ├── data/local_database.dart    # esquema SQLite
    │   ├── data/lap_local_store.dart   # consultas locales
    │   ├── data/race_api_client.dart   # HTTP
    │   ├── data/race_repository.dart   # offline-first + sync
    │   └── ui/race_screen.dart  ui/leaderboard_screen.dart  ui/widgets/car_viewer.dart
    └── test/local_standings_test.dart
```

## Por qué cada regla vive en su capa

| Regla | Capa | Motivo |
|---|---|---|
| `lap_ms` > 40 000 ms y ≤ 10 min | `business/model.rs` | Es regla del juego: igual para `/laps`, `/sync/batch` y tests. |
| No duplicar el mismo UUID | `business/service.rs` decide (Created / AlreadyExists / IdConflict); `persistence` la hace **atómica** con `ON CONFLICT DO NOTHING` + PK | Negocio define el significado; la BD garantiza que no haya carreras. |
| Puntos F1 y orden | `business/points.rs`, `standings.rs` | Ni el SQL ni el handler deciden cuántos puntos vale un puesto. |
| Código HTTP (201/200/409/422/503) | `presentation/error.rs`, `handlers.rs` | Negocio habla de "conflicto", no de "409". |
| SQL, `FromRow`, errores de driver | `persistence/` | Único lugar que conoce `sqlx`; se puede cambiar de motor sin tocar reglas. |
| Generar UUID, cola `pending`, caché | Móvil | La app es solo frontend: guarda y sincroniza, pero **no** es autoridad (solo avisa si una vuelta será rechazada). |

`business/` no importa `axum` ni `sqlx` (ni siquiera `serde`): compruébalo con `grep -rE "use (axum|sqlx|serde)" backend/src/business`.

## Backend

```bash
docker compose up --build          # API en http://localhost:8080
cd backend && cargo test           # tests de negocio sin PostgreSQL
```

| Método | Ruta | Respuesta |
|---|---|---|
| POST | `/laps` | 201 nueva · 200 reintento idéntico (`duplicate: true`) · 409 mismo id con otros datos · 422 regla violada |
| POST | `/sync/batch` `{ "laps": [...] }` | 200 con `accepted`/`duplicate`/`rejected` por vuelta (máx. 500) |
| GET | `/leaderboard?track_id=monza&updated_after=<RFC3339>` | Tabla completa con `points`, `gap_ms`, `server_time`; `changed:false` y sin filas si no hubo cambios |

Ejemplo:

```bash
curl -X POST localhost:8080/laps -H 'content-type: application/json' -d '{
  "id":"0b6c6f4e-8a51-4f53-9a4b-0c8f1f0d6a11","driver_id":"drv-01","driver_name":"Alex Rivera",
  "track_id":"monza","lap_ms":81234,"recorded_at":"2026-12-21T15:00:00Z"}'
curl "localhost:8080/leaderboard?track_id=monza"
```

`updated_after` se compara con un margen de 5 s (`SYNC_OVERLAP_SECS`) para no perder vueltas que se confirman mientras se calcula la tabla.

## App móvil

```bash
cd mobile
# 1) Modelo 3D (Blender 4.x). También puede lanzarse desde blender-mcp.
blender --background --python blender/generate_f1_car.py -- assets/models
# 2) Carpetas de plataforma (no sobrescribe lib/ ni el AndroidManifest incluido)
flutter create . --platforms=android,ios --project-name formula_uno
flutter pub get
flutter test
# 3) Ejecutar (emulador Android -> host = 10.0.2.2)
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8080
```

Para generar un APK e instalarlo en un teléfono, ver [Ejecución](docs/INFORME.md#12-ejecución) en el informe.

En iOS añadir `NSAppTransportSecurity > NSAllowsLocalNetworking` en `Info.plist` para usar `http://` en desarrollo.

Flujo offline-first:

1. **Iniciar / Registrar vuelta**: el tiempo simulado (1 s real = 25 s de carrera) se guarda **al instante** en SQLite con UUID v4 y `sync_status='pending'`, con o sin red.
2. **Clasificación**: siempre lee SQLite (última tabla oficial + vueltas pendientes, marcadas como *provisional*).
3. **Sincronizar**: envía pendientes a `POST /sync/batch` en lotes; `accepted`/`duplicate` → `synced`, `rejected` → `rejected` con motivo. Luego descarga `GET /leaderboard?updated_after=<último server_time>` por circuito. Si la red falla, nada se pierde: lo no confirmado sigue `pending` y reenviarlo es seguro gracias a la idempotencia por UUID.

## Herramientas de Blender del curso (MCP + skills)

| Recurso | Cómo se usa en el proyecto |
|---|---|
| [mcp-for-blender](https://github.com/ahujasid/mcp-for-blender) (`tools/mcp-for-blender`) | Addon instalado en Blender 5.2.6 (servidor en `localhost:9876`) y servidor MCP registrado en `.mcp.json` (`uvx mcp-for-blender`). El monoplaza se construye **en vivo** dentro de Blender con `python tools/run_via_mcp.py` (comando `execute_code`), que además exporta el GLB. |
| [blender-skills](https://github.com/arjun988/blender-skills) (`.claude/skills/`) | 96 skills instalados en el proyecto. Aplicados: **vehicle-artist** (proporciones reales: 5,60 m de largo, batalla 3,6 m; sistemas separados `SM_Vehicle_Body_*`, `SM_Vehicle_Wheel_*`, `SM_Vehicle_Light_Rain`; ruedas animadas independientes), **materials** (`MAT_*`, emisivo para la luz de lluvia), **hard-surface** (biseles) y **export-pipeline** (GLB +Y arriba, transformaciones aplicadas, medición de dimensiones). |
| [blenderwright](https://github.com/HoldMyBeer-gg/blenderwright) (`tools/blenderwright`) | Alternativa de servidor MCP (Python crudo desactivado por defecto). Se dejó clonado como referencia; se usa uno solo de los dos servidores. |

Los repositorios de terceros (`tools/*/`) y las skills (`.claude/`) no se incluyen aquí; se obtienen de los enlaces de la tabla.

Pasos para reproducir:

```bash
uvx mcp-for-blender install-addon        # addon en Blender (luego activarlo / reiniciar Blender)
claude mcp add blender -s project -- uvx mcp-for-blender
python tools/run_via_mcp.py              # construye el auto en el Blender abierto y exporta el GLB
```

Al abrir de nuevo Claude Code en esta carpeta, acepta el servidor `blender` de `.mcp.json` para que las herramientas MCP (`get_scene_info`, `execute_code`, capturas del viewport, etc.) estén disponibles directamente en el chat.
