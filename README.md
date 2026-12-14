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
- Writable storage for bind mounts and Docker volumes. The base stack includes Kafka and a Spark JVM. Airflow adds an API server, scheduler and DAG processor, so enable it when scheduling is needed.

Copy [`.env.example`](.env.example) to `.env` if you have no existing configuration. Replace the password and secret placeholders, use a generated Airflow Fernet key and JWT secret, and keep `.env` out of Git. Use a URL-safe `AEROFLOW_AIRFLOW_PASSWORD` because Compose inserts it into the metadata connection URI. Reuse the existing credentials and Compose project name when opening an existing PostgreSQL volume.

## Start with live data

Run from the repository root. Load weather before starting the simulator so it can receive a published operation decision. Fresh weather may still produce a hold under the seeded academic rules.

```bash
docker compose --profile streaming up -d --build --wait postgres kafka backend frontend streaming
docker compose --profile batch run --rm weather-batch
docker compose up -d --build simulation
docker compose ps
curl -fsS http://127.0.0.1:8000/health
```

After flights have streamed and aircraft have reached the gates, publish historical statistics.

```bash
docker compose --profile batch run --rm analytics-batch
```

Open the frontend, then select an aircraft to see details and the planned and recorded tracks. Open Airport Statistics after the analytics job succeeds. Substitute your configured backend host port in the health command if it differs from 8000. The health endpoint checks HTTP liveness. Use `/api/radar/aircraft`, `/api/weather/current` or the UI to check published data.

| Service | Default access | Configuration |
| --- | --- | --- |
| Frontend | `http://127.0.0.1:5173` | `FRONTEND_PORT` |
| FastAPI | `http://127.0.0.1:8000` with interactive API docs at `/docs` | `BACKEND_PORT` |
| Airflow UI/API | `http://127.0.0.1:8081` when orchestration is enabled | `AIRFLOW_PORT` |
| PostgreSQL and Kafka | `postgres:5432` and `kafka:9092` on the Compose network | Internal service addresses in [Compose](docker-compose.yml) |

The host defaults above are the committed configuration. Set unused host ports in `.env` or the shell if other projects are running. `VITE_API_BASE_URL` defaults to `http://localhost:8000`. With that loopback URL in Compose, Vite proxies `/api` and `/ws/live` to the internal backend at `backend:8000`.

| Settings | Use |
| --- | --- |
| `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_TOPIC`, `KAFKA_RETENTION_MS` | Shared broker/topic configuration. The default topic is `aeroflow.simulation.events.v1` and retention is seven days. |
| `SIM_GENERATION_INTERVAL_S`, `SIM_UPDATE_INTERVAL_S`, `SIM_MOVEMENT_SPEED_MAP_UNITS_S`, `SIM_GATE_DURATION_S`, `SIM_RANDOM_SEED` | Flight generation, tick cadence, movement, gate dwell and repeatable random choices. |
| `SIM_WEATHER_API_URL`, `SIM_WEATHER_POLL_INTERVAL_S`, `SIM_WEATHER_REQUEST_TIMEOUT_S` | Simulator access to published weather decisions. |
| `WEATHER_API_URL`, `WEATHER_MAX_AGE_MINUTES` | Weather provider URL and freshness limit. The default provider is Open-Meteo and the default limit is 60 minutes in both batch and API. |
| `AEROFLOW_STORAGE_ROOT` | Root for file archives and quarantine, defaulting to `./storage`. Set an absolute path when using another worktree with the same archives. |

Kafka readiness creates the missing topic before dependent services start. After changing `KAFKA_RETENTION_MS`, recreate Kafka with the new environment and run `docker compose exec -T kafka sh /opt/aeroflow/create-topic.sh` to apply the settings to the existing topic. Keep the existing Kafka volume.

## Schedule and rerun batches

```bash
docker compose --profile orchestration up -d airflow-api airflow-scheduler airflow-dag-processor
docker compose --profile orchestration ps
```

Compose initializes Airflow's separate metadata database and local admin user. Sign in with the configured credentials and unpause `weather_ingestion` and `analytics_refresh`. Weather runs at :00 and :30 UTC, and analytics runs at :05 and :35 UTC. Each DAG allows one active run and gives a failed task up to two retries, two minutes apart. Automatic catchup is disabled. If the older Windows scheduled task was installed, remove it before unpausing weather ingestion.

For a same-interval rerun, clear the task in its original Airflow run. For manual jobs and recovery details, see the [weather batch](pipelines/batch/weather/README.md), [analytics batch](pipelines/batch/analytics/README.md) and [recovery guide](docs/integration.md#failure-recovery-and-reruns).

## Upgrade or stop safely

Fresh PostgreSQL volumes run the schema, views, migration 003 and the seed. The startup hook applies migrations 003 and 004 on both fresh and existing volumes. Migration 003 repairs curated event validation and migration 004 publishes radar watermark metadata. Both can be reapplied safely.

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
