# AeroFlow Intelligence

AeroFlow is a local academic data platform for a fictional airport. It combines simulated aircraft events with Open-Meteo weather observations and publishes a live radar, weather intelligence, an airport overview and historical statistics.

## Architecture

| Stage | Implementation |
| --- | --- |
| Collect | A Python simulator generates aircraft, flights, positions and lifecycle events using the versioned V2 airport layout. A Python batch job fetches current and hourly observations from Open-Meteo. |
| Ingest | Kafka 4.1.2 in single-node KRaft mode carries one simulation topic. Spark Structured Streaming 4.1.3 validates and persists Kafka microbatches. The weather batch archives and validates API responses. |
| Store | Local files hold raw records and quarantine entries. PostgreSQL 16.11 separates reference and operational data, accepted input, curated records, analytics facts, monitoring and published views. |
| Compute | PostgreSQL views derive live airport and weather state. A SQL batch rebuilds flight and gate facts after a quality gate. Airflow 3.3.0 with LocalExecutor schedules weather and analytics independently. |
| Consume | FastAPI on Python 3.12 serves REST and full WebSocket snapshots from published views. React 19 and Vite 8 render the four pages, with D3 for map navigation and Recharts for charts. |

The simulator sends events through Kafka and polls published weather operation decisions through the API. The browser uses REST and WebSocket through the Vite proxy. See the [integration guide](docs/integration.md) for the data flow, schemas, component ownership, ADRs and KPI lineage.

## Prerequisites

- Docker Engine or Docker Desktop with Compose 2.30 or later for the PostgreSQL startup hook.
- Network access to fetch container images, build dependencies and the Spark Kafka connector on first use, and to reach Open-Meteo for weather ingestion.
- Writable storage for bind mounts and Docker volumes. The default stack includes Kafka, a Spark JVM and the Airflow API server, scheduler and DAG processor.

Copy [`.env.example`](.env.example) to `.env` if you have no existing configuration. Replace the password and secret placeholders, use a generated Airflow Fernet key and JWT secret, and keep `.env` out of Git. Use a URL-safe `AEROFLOW_AIRFLOW_PASSWORD` because Compose inserts it into the metadata connection URI. Reuse the existing credentials and Compose project name when opening an existing PostgreSQL volume.

## Start with live data

Run from the repository root.

```bash
docker compose up -d
docker compose ps
```

Compose starts the simulator, Spark Streaming, frontend, backend, PostgreSQL, Kafka and Airflow. After PostgreSQL passes its migration checks, `airflow-init` migrates Airflow's metadata database, creates the local admin if needed and attempts an immediate Open-Meteo ingestion when observations are missing or stale. A fresh observation or an active weather ingestion makes the startup job skip the provider request. If ingestion fails, Airflow still starts and missing or stale weather remains `UNKNOWN`. View the startup attempt with `docker compose logs airflow-init`.

Open the frontend and select an aircraft to see its details and tracks. The simulator picks up published weather decisions through the backend. Fresh weather can still lead to a hold under the seeded rules. Airport Statistics updates after a successful analytics run. The backend's `/health` endpoint checks HTTP liveness. Use `/api/radar/aircraft`, `/api/weather/current` or the UI to check published data.

| Service | Default access | Configuration |
| --- | --- | --- |
| Frontend | `http://127.0.0.1:5173` | `FRONTEND_PORT` |
| FastAPI | `http://127.0.0.1:8000` with interactive API docs at `/docs` | `BACKEND_PORT` |
| Airflow UI/API | `http://127.0.0.1:8081` | `AIRFLOW_PORT` |
| PostgreSQL and Kafka | `postgres:5432` and `kafka:9092` on the Compose network | Internal service addresses in [Compose](docker-compose.yml) |

The host defaults above are the committed configuration. Set unused host ports in `.env` or the shell if other projects are running. `VITE_API_BASE_URL` defaults to `http://localhost:8000`. With that loopback URL in Compose, Vite proxies `/api` and `/ws/live` to the internal backend at `backend:8000`.

| Settings | Use |
| --- | --- |
| `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC`, `KAFKA_RETENTION_MS` | Shared broker/topic configuration. The default topic is `aeroflow.simulation.events.v1` and retention is seven days. |
| `SIM_GENERATION_INTERVAL_S`, `SIM_UPDATE_INTERVAL_S`, `SIM_MOVEMENT_SPEED_MAP_UNITS_S`, `SIM_GATE_DURATION_S`, `SIM_RANDOM_SEED` | Flight generation, tick cadence, movement, gate dwell and repeatable random choices. |
| `SIM_MAX_WAITING_AIRCRAFT` | Maximum aircraft waiting to enter the radar, defaulting to 10. Generation pauses at capacity and resumes when an aircraft enters. |
| `SIM_ENFORCE_WEATHER` | Initial PostgreSQL setting for weather enforcement, defaulting to `true`. Use the settings API to change the stored value. |
| `SIM_WEATHER_API_URL`, `SIM_WEATHER_POLL_INTERVAL_S`, `SIM_WEATHER_REQUEST_TIMEOUT_S` | Simulator polling for published weather decisions and the enforcement setting from the same API origin. |
| `WEATHER_API_URL`, `WEATHER_MAX_AGE_MINUTES` | Weather provider URL and freshness limit. The default provider is Open-Meteo and the default limit is 60 minutes in both batch and API. |
| `AEROFLOW_STORAGE_ROOT` | Root for file archives and quarantine, defaulting to `./storage`. Set an absolute path when using another worktree with the same archives. |

Kafka readiness creates the missing topic before dependent services start. After changing `KAFKA_RETENTION_MS`, recreate Kafka with the new environment and run `docker compose exec -T kafka sh /opt/aeroflow/create-topic.sh` to apply the settings to the existing topic. Keep the existing Kafka volume.

## Change weather enforcement at runtime

GET returns the stored setting. PUT takes a JSON boolean in `enabled` and returns the persisted value. The simulator applies changes after its next successful settings poll. It waits 10 seconds between polling cycles by default. During settings API failures it uses its last valid value, or enabled before the first successful poll. Use your configured `BACKEND_PORT` in the commands.

```bash
curl -fsS http://127.0.0.1:8000/api/settings/weather-enforcement
curl -fsS -X PUT -H 'Content-Type: application/json' \
  -d '{"enabled":false}' http://127.0.0.1:8000/api/settings/weather-enforcement
```

When enforcement is disabled, the simulator bypasses weather checks for radar entry and departure from the gate. Queue and resource constraints still apply. Weather ingestion and publication continue. Previously recorded delays keep their original causes. Any client that can reach the local API can read or change the setting.

## Schedule and rerun batches

`weather_ingestion` and `analytics_refresh` start unpaused on fresh installations. Airflow preserves the pause state of existing DAGs. Sign in with the configured admin credentials to inspect runs or unpause DAGs that were previously paused. Weather runs at :00 and :30 UTC, and analytics runs at :05 and :35 UTC. Each DAG allows one active run and gives a failed task up to two retries, two minutes apart. Automatic catchup is disabled. Remove any older Windows scheduled task for weather ingestion before starting the stack.

The one-shot batch services are available for optional manual runs.

```bash
docker compose --profile batch run --rm weather-batch
docker compose --profile batch run --rm analytics-batch
```

For a same-interval rerun, clear the task in its original Airflow run. For manual jobs and recovery details, see the [weather batch](pipelines/batch/weather/README.md), [analytics batch](pipelines/batch/analytics/README.md) and [recovery guide](docs/integration.md#failure-recovery-and-reruns).

## Upgrade or stop safely

Fresh PostgreSQL volumes run the schema, views, migration 003 and the seed. The startup hook applies migrations 003 through 006 on both fresh and existing volumes. Migration 003 repairs curated event validation, migration 004 publishes radar watermark metadata, migration 005 adds actual movement counts to Airport Overview and migration 006 initializes the stored weather enforcement setting. These migrations can be reapplied safely.

```bash
docker compose up -d --wait postgres
docker compose exec -T --user postgres postgres sh /opt/aeroflow/event-trigger-migration.sh check
```

Use the same Compose project name, credentials and archive root for upgrades and restarts. To apply the hook manually to a running PostgreSQL container with the updated mounts, use the same command with `apply` in place of `check`. Keep `postgres_data`, `kafka_data` and `streaming_checkpoints` with their matching archives. Use `docker compose --profile '*' stop` to stop the stack while preserving data. Use `docker compose --profile '*' config --quiet` to validate configuration without starting services.

## Documentation and contracts

- [Implementation specification and course acceptance criteria](docs/AeroFlow_Implementation_Spec.md)
- [Integration guide, data dictionary, ADRs and KPI lineage](docs/integration.md)
- [Demonstration procedure](docs/demo.md)
- [Entity schemas](contracts/data/entities.schema.json), [simulation envelope](contracts/events/simulation-event.schema.json), [Kafka topic](contracts/events/topic.yaml) and [public API contract](contracts/api/public.openapi.yaml)
- [V2 airport layout](database/seed/airport_layout.json), [V2 paths](database/seed/paths.json) and [airline seed](database/seed/airlines.json)
