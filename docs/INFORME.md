# Informe técnico: Formula Uno

App móvil de tiempos de vuelta estilo F1 que funciona sin conexión y se sincroniza con un servidor propio.

![Monoplaza 3D de la app, con los colores de Emelec](img/monoplaza.png)

## Contenido

1. [Resumen](#1-resumen)
2. [Cómo se usa la app](#2-cómo-se-usa-la-app)
3. [Arquitectura general](#3-arquitectura-general)
4. [Arquitectura del backend](#4-arquitectura-del-backend)
5. [Arquitectura de la app móvil](#5-arquitectura-de-la-app-móvil)
6. [Flujos principales](#6-flujos-principales)
7. [Modelo de datos](#7-modelo-de-datos)
8. [API](#8-api)
9. [Reglas del juego](#9-reglas-del-juego)
10. [Decisiones de diseño](#10-decisiones-de-diseño)
11. [Pruebas](#11-pruebas)
12. [Ejecución](#12-ejecución)
13. [Limitaciones y mejoras](#13-limitaciones-y-mejoras)

## 1. Resumen

El usuario elige un piloto y un circuito, simula una vuelta con un cronómetro y compite en una clasificación con puntos de F1. La app guarda cada vuelta en el teléfono en el momento, con o sin red. Cuando el usuario pulsa **Sincronizar**, envía las vueltas pendientes y descarga la clasificación oficial.

| Parte | Tecnología | Responsabilidad |
|---|---|---|
| App móvil | Flutter (Dart), SQLite con `sqflite` | Interfaz, registro local y sincronización |
| Modelo 3D | Blender, GLB, `model_viewer_plus` | Monoplaza interactivo de la pantalla de carrera |
| Backend | Rust, `axum` | Reglas del juego y clasificación oficial |
| Base de datos | PostgreSQL 16, `sqlx` | Almacenamiento central de las vueltas |
| Despliegue | Docker Compose | Levanta la API y la base de datos juntas |

## 2. Cómo se usa la app

La app tiene dos pestañas.

**Carrera**

1. Se elige el piloto y el circuito (Monza, Spa-Francorchamps, Interlagos o Suzuka).
2. **Iniciar vuelta** arranca el cronómetro. Un segundo real equivale a 25 segundos de carrera, así que una vuelta de unos 80 s se simula en unos 3 s. El auto 3D gira más rápido y se activa su animación.
3. **Registrar vuelta** detiene el cronómetro y guarda el tiempo.
4. La lista inferior muestra las últimas vueltas y su estado: pendiente, sincronizada o rechazada, con el motivo.

**Clasificación**

1. Se elige el circuito para ver posición, mejor vuelta, diferencia con el líder y puntos.
2. Si el mejor tiempo de un piloto viene de una vuelta sin enviar, aparece como *provisional*.
3. **Sincronizar** muestra cuántas vueltas hay pendientes y, al pulsarlo, las envía. La sincronización es manual.

## 3. Arquitectura general

```mermaid
flowchart LR
    U([Usuario])
    subgraph Movil["Teléfono Android"]
        APP["App Flutter"]
        SQLITE[("SQLite")]
        GLB["Monoplaza 3D<br/>f1_car.glb"]
    end
    subgraph Servidor["PC con Docker Compose"]
        API["API Rust / axum<br/>puerto 8080"]
        PG[("PostgreSQL 16")]
    end
    U --> APP
    APP <-->|"lee y escribe siempre"| SQLITE
    APP --> GLB
    APP <-->|"HTTP + JSON<br/>solo al sincronizar"| API
    API <-->|"SQL"| PG
```

Es una arquitectura **cliente-servidor** con un cliente **offline-first**. Cada lado tiene un papel distinto:

- **SQLite** es la fuente de los datos que se ven en el teléfono. La interfaz nunca espera a la red para mostrar o guardar algo.
- **El backend** es la autoridad: decide qué vueltas valen y cuántos puntos da cada posición.

## 4. Arquitectura del backend

El backend usa **tres capas** con inversión de dependencias.

```mermaid
flowchart TB
    MAIN["main.rs<br/>une las capas"]
    subgraph P["Presentación: presentation/"]
        H["handlers.rs"]
        D["dto.rs"]
        E["error.rs"]
    end
    subgraph N["Negocio: business/"]
        S["RaceService"]
        M["Modelo y reglas<br/>model.rs, points.rs, standings.rs"]
        T{{"trait RaceRepository"}}
    end
    subgraph R["Persistencia: persistence/"]
        PGR["PgRaceRepository"]
    end
    DB[("PostgreSQL")]
    H --> S
    S --> M
    S --> T
    PGR -.->|implementa| T
    PGR --> DB
    MAIN -.-> P
    MAIN -.-> N
    MAIN -.-> R
```

| Capa | Qué hace | Qué no hace |
|---|---|---|
| Presentación | Convierte JSON en tipos de negocio y los resultados en códigos HTTP | No contiene reglas del juego |
| Negocio | Valida vueltas, evita duplicados, calcula posiciones y puntos | No importa `axum` ni `sqlx` |
| Persistencia | Ejecuta el SQL y traduce los errores de la base | No decide puntos ni posiciones |

La capa de negocio define el contrato `RaceRepository` y la de persistencia lo cumple. Así, las reglas se prueban con un repositorio en memoria, y se podría cambiar de base de datos sin tocarlas.

## 5. Arquitectura de la app móvil

```mermaid
flowchart TB
    subgraph UI["Interfaz: lib/ui"]
        RS["RaceScreen"]
        LS["LeaderboardScreen"]
        CV["CarViewer"]
    end
    subgraph DATA["Datos: lib/data"]
        REPO["RaceRepository<br/>fachada offline-first"]
        STORE["LapLocalStore"]
        CLIENT["RaceApiClient"]
        LDB["LocalDatabase"]
    end
    subgraph DOM["Dominio: lib/domain"]
        MOD["models.dart"]
        MERGE["mergeStandings"]
    end
    RS --> REPO
    RS --> CV
    LS --> REPO
    REPO --> STORE
    REPO --> CLIENT
    REPO --> MERGE
    STORE --> LDB
    LDB --> SQL[("SQLite")]
    CLIENT --> API["API"]
    MERGE --> MOD
```

Las pantallas solo conocen `RaceRepository`. No saben si un dato viene del servidor o del teléfono. La función pura `mergeStandings` combina la última clasificación oficial con las vueltas pendientes.

## 6. Flujos principales

### 6.1 Registrar una vuelta

Funciona igual en modo avión, porque no usa la red.

```mermaid
sequenceDiagram
    actor U as Usuario
    participant P as RaceScreen
    participant R as RaceRepository
    participant S as SQLite
    U->>P: Iniciar vuelta
    P->>P: Cronómetro x25
    U->>P: Registrar vuelta
    P->>R: recordLap(piloto, circuito, tiempo)
    R->>R: Genera UUID v4
    R->>S: INSERT con estado pending
    S-->>P: Guardada
    P-->>U: Aviso con el tiempo
```

Si el tiempo es de 40 s o menos, la app avisa de que el servidor la rechazará, pero la guarda igualmente.

### 6.2 Sincronizar (Borde, Control, Modelo)

La sincronización sigue el patrón **BCM**. La app y el backend son dos sistemas, y cada uno tiene sus propios roles:

| Rol | App móvil | Backend |
|---|---|---|
| **Borde (B)**: habla con el exterior | `LeaderboardScreen` con el usuario, `RaceApiClient` con el servidor | `handlers.rs` y `dto.rs` con la app |
| **Control (C)**: coordina el proceso | `RaceRepository` | `RaceService` |
| **Modelo (M)**: datos, reglas y almacenamiento | `LocalLap`, `LeaderboardRow`, `LapLocalStore` (SQLite) | `NewLap`, `Lap`, `standings.rs`, `PgRaceRepository` (PostgreSQL) |

El usuario solo interactúa con un borde, los bordes no acceden al almacenamiento y el modelo no llama a los otros dos roles. Los dos sistemas se comunican de borde a borde, por HTTP.

**Subida de las vueltas pendientes**

```mermaid
sequenceDiagram
    actor U as Usuario
    box rgba(33, 150, 243, 0.15) App móvil
        participant LS as B: LeaderboardScreen
        participant RR as C: RaceRepository
        participant ST as M: LapLocalStore
        participant AC as B: RaceApiClient
    end
    box rgba(255, 152, 0, 0.15) Backend
        participant H as B: handlers
        participant SV as C: RaceService
        participant LP as M: NewLap / Lap
        participant PG as M: PgRaceRepository
    end
    U->>LS: Pulsa Sincronizar
    LS->>RR: sync()
    loop Mientras haya pendientes (lotes de 500)
        RR->>ST: pendingLaps()
        ST-->>RR: Vueltas pending
        RR->>AC: syncBatch(vueltas)
        AC->>H: POST /sync/batch
        H->>SV: sync_batch(vueltas)
        loop Por cada vuelta
            SV->>LP: validate()
            alt Cumple las reglas
                LP-->>SV: Lap válida
                SV->>PG: insert_if_absent(lap)
                PG-->>SV: Insertada o ya existente
            else Incumple una regla
                LP-->>SV: Error con el motivo
            end
        end
        SV-->>H: Resultado por vuelta
        H-->>AC: 200 accepted, duplicate o rejected
        AC-->>RR: BatchResult
        RR->>ST: applySyncResults()
    end
```

`applySyncResults()` marca las vueltas como `synced` o `rejected` en una sola transacción. Si un id ya existe con otros datos, `RaceService` también la devuelve como `rejected`.

**Descarga de la clasificación**

```mermaid
sequenceDiagram
    actor U as Usuario
    box rgba(33, 150, 243, 0.15) App móvil
        participant LS as B: LeaderboardScreen
        participant RR as C: RaceRepository
        participant ST as M: LapLocalStore
        participant AC as B: RaceApiClient
    end
    box rgba(255, 152, 0, 0.15) Backend
        participant H as B: handlers
        participant SV as C: RaceService
        participant PG as M: PgRaceRepository
        participant SD as M: standings
    end
    loop Por cada circuito
        RR->>ST: lastServerTime()
        ST-->>RR: Última marca de tiempo
        RR->>AC: leaderboard(circuito, marca)
        AC->>H: GET /leaderboard
        H->>SV: leaderboard()
        opt La app envió updated_after
            SV->>PG: track_changed_since()
            PG-->>SV: Sí o no
        end
        alt Hubo cambios o es la primera descarga
            SV->>PG: laps_for_track()
            PG-->>SV: Vueltas del circuito
            SV->>SD: compute_standings()
            SD-->>SV: Posiciones y puntos
            SV-->>H: Tabla completa
            H-->>AC: 200 changed = true
            AC-->>RR: LeaderboardDownload
            RR->>ST: replaceLeaderboard()
        else Sin cambios
            SV-->>H: Sin filas
            H-->>AC: 200 changed = false
            AC-->>RR: LeaderboardDownload
            RR->>ST: touchServerTime()
        end
    end
    RR-->>LS: SyncReport
    LS->>RR: leaderboard() y pendingCount()
    RR->>ST: Lee los datos locales
    ST-->>RR: Caché, vueltas y pendientes
    RR-->>LS: Clasificación actualizada
    LS-->>U: Tabla y resumen
```

Si la red falla a mitad, lo que no se confirmó sigue como `pending` y se envía en el siguiente intento.

### 6.3 Estados de una vuelta en el teléfono

```mermaid
stateDiagram-v2
    [*] --> pending: se registra
    pending --> pending: falla la red
    pending --> synced: accepted o duplicate
    pending --> rejected: incumple una regla
    synced --> [*]
    rejected --> [*]
```

### 6.4 Validación en el servidor

```mermaid
flowchart TD
    A["Llega una vuelta"] --> B{"¿Más de 40 s y<br/>hasta 10 min?"}
    B -- No --> X["Rechazada"]
    B -- Sí --> C{"¿Campos válidos?"}
    C -- No --> X
    C -- Sí --> D{"¿El UUID ya existe?"}
    D -- No --> OK["Se guarda: accepted"]
    D -- Sí --> F{"¿Mismos datos?"}
    F -- Sí --> DUP["No se repite: duplicate"]
    F -- No --> X
```

### 6.5 Mostrar la clasificación

```mermaid
flowchart LR
    C[("leaderboard_cache<br/>última tabla oficial")] --> M["mergeStandings"]
    L[("laps<br/>solo pending")] --> M
    M --> O["Mejor vuelta por piloto,<br/>orden, diferencia y puntos"]
    O --> V["Pantalla<br/>marca las provisionales"]
```

## 7. Modelo de datos

**PostgreSQL** tiene una sola tabla. La clasificación no se guarda: se calcula a partir de las vueltas.

```mermaid
erDiagram
    laps {
        UUID id PK "generado en el móvil"
        TEXT driver_id
        TEXT driver_name
        TEXT track_id
        BIGINT lap_ms "mayor que 0"
        TIMESTAMPTZ recorded_at "hora del dispositivo"
        TIMESTAMPTZ received_at "hora del servidor"
    }
```

**SQLite** tiene tres tablas, sin claves foráneas entre ellas:

| Tabla | Contenido |
|---|---|
| `laps` | Vueltas de este teléfono, con `sync_status` y `reject_reason` |
| `leaderboard_cache` | Última clasificación oficial, por circuito y piloto |
| `sync_meta` | Hora del servidor de la última descarga de cada circuito |

## 8. API

| Método | Ruta | Uso | Respuestas |
|---|---|---|---|
| GET | `/health` | Comprobar que la API está activa | 200 |
| POST | `/laps` | Registrar una vuelta | 201 nueva, 200 repetida, 409 mismo id con otros datos, 422 regla incumplida |
| POST | `/sync/batch` | Enviar hasta 500 vueltas | 200 con el estado de cada una, 413 si hay demasiadas |
| GET | `/leaderboard` | Clasificación de `track_id`, con `updated_after` opcional | 200, 422 |

Si la base de datos no está disponible, `/laps`, `/sync/batch` y `/leaderboard` responden 503. La app usa `/sync/batch` y `/leaderboard`; `/laps` queda para otros clientes y pruebas.

## 9. Reglas del juego

- Una vuelta válida dura **más de 40 s y como máximo 10 min**.
- Cuenta la **mejor vuelta** de cada piloto en cada circuito.
- Los puntos son **25, 18, 15, 12, 10, 8, 6, 4, 2 y 1** para los diez primeros.
- En caso de empate gana quien marcó antes el tiempo; si persiste, decide el id del piloto.

## 10. Decisiones de diseño

| Decisión | Motivo | Coste |
|---|---|---|
| Guardar primero en SQLite | La app responde igual con red o sin ella | Hay dos copias de los datos que sincronizar |
| Generar el UUID en el teléfono | Reenviar una vuelta no la duplica (idempotencia) | El servidor debe detectar ids repetidos con otros datos |
| Evaluar cada vuelta del lote por separado | Una vuelta inválida no bloquea a las demás | La respuesta es más detallada |
| Devolver la clasificación completa si hay cambios | Una vuelta nueva puede mover a todos los pilotos | Se transfieren más datos |
| Margen de 5 s en `updated_after` | No se pierden vueltas que se guardan mientras se calcula la tabla | A veces se descarga una tabla que ya se tenía |
| Reglas solo en la capa de negocio | Se aplican igual en todas las rutas | La app repite los puntos para la vista provisional |

## 11. Pruebas

| Dónde | Cantidad | Qué cubren |
|---|---|---|
| Backend, `business/tests.rs` | 20 | Límites de tiempo, puntos, duplicados, lotes y clasificación |
| App, `test/local_standings_test.dart` | 5 | Formato de tiempos, tabla provisional, vuelta sin conexión y sincronización |

Las pruebas del backend se ejecutan al construir la imagen Docker: si una falla, la imagen no se genera. No hay pruebas automáticas de `PgRaceRepository`, de los handlers HTTP ni de la interfaz.

## 12. Ejecución

**Backend**

```bash
docker compose up --build -d
curl "http://localhost:8080/leaderboard?track_id=monza"
```

**APK para un teléfono**

El teléfono y la PC deben estar en la misma red. Hay que sustituir `IP_DE_LA_PC` por la IP local del equipo.

```bash
cd mobile
flutter pub get
flutter test
flutter build apk --release --dart-define=API_BASE_URL=http://IP_DE_LA_PC:8080
```

El archivo queda en `mobile/build/app/outputs/flutter-apk/app-release.apk` y requiere Android 7 o superior.

## 13. Limitaciones y mejoras

| Limitación actual | Mejora propuesta |
|---|---|
| No hay usuarios ni autenticación | Inicio de sesión y token por usuario |
| Usa HTTP sin cifrar y CORS abierto, pensado para desarrollo | HTTPS y orígenes restringidos |
| La dirección del servidor queda fija al compilar | Pantalla de ajustes o un dominio estable |
| La sincronización es manual | Sincronizar al recuperar la conexión |
| Si las vueltas se envían pero falla la descarga, dejan de verse en la tabla hasta la siguiente sincronización | Mantenerlas en la vista hasta recibir la tabla nueva |
| Pilotos y circuitos están fijos en el código | Descargarlos del servidor |
| El APK usa la firma de depuración | Clave propia para publicar |
| La clasificación lee todas las vueltas del circuito | Obtener la mejor por piloto desde SQL si crece el volumen |
