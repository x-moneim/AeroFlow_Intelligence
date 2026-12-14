# AeroFlow Intelligence

Fictional airport data project with a Kafka simulator, Spark consumer, PostgreSQL marts, FastAPI read API and React frontend. The batch profile provides one-shot weather and analytics jobs.

## Start the local foundation

1. Use Docker Compose 2.30 or later for the PostgreSQL startup hook.
2. Copy `.env.example` to `.env` and replace every password and Airflow secret with a local value. Keep `.env` out of Git. Use URL-safe characters for `AEROFLOW_AIRFLOW_PASSWORD`, which appears in an Airflow connection URI.
3. Start the core services and streaming worker.

```bash
docker compose --profile streaming up --build -d --wait
docker compose ps
curl -fsS http://127.0.0.1:8000/health
```

Open the frontend at `http://127.0.0.1:5173` by default. Postgres and Kafka stay on the Compose network. The frontend, backend and Airflow API bind to localhost, with Airflow on port `8081` by default. Set `AIRFLOW_PORT=8081` in an older `.env` that still specifies `8080` where that port is occupied.

Kafka readiness creates the configured topic before the simulator and streaming worker start. The topic setup, producer and consumer share `KAFKA_BOOTSTRAP_SERVERS` and `KAFKA_TOPIC`. After changing retention on an existing topic, run `docker compose exec -T kafka sh /opt/aeroflow/create-topic.sh` to apply it. Set `WEATHER_MAX_AGE_MINUTES` to configure both the weather batch and the API freshness checks.

The streaming checkpoint and Ivy cache use named volumes. Raw and quarantine files are stored under `storage/`. Streaming and weather startup prepare their output directories before launching as the Spark user. When running from another worktree against the original project volumes, set `AEROFLOW_STORAGE_ROOT` to the original checkout's absolute `storage` path to keep writing to the same archives.

## Schedule the batch pipelines

Start the Airflow API, scheduler and DAG processor using their separate metadata database.
Use the existing Compose project name and environment file when starting Airflow from an integration worktree.

```bash
docker compose --profile orchestration up -d airflow-api airflow-scheduler airflow-dag-processor
```

Open Airflow at `http://127.0.0.1:8081` and unpause `weather_ingestion` and `analytics_refresh`.
Weather runs at :00 and :30 UTC. Analytics runs independently at :05 and :35 UTC. Each DAG allows one active run and two retries per task, two minutes apart. Both DAGs have automatic catchup disabled.
To rerun a scheduled interval, clear its task in the original DAG run. Airflow uses that run's data interval for every attempt.

If the previous Windows schedule was installed, remove it before enabling the DAGs using `Unregister-ScheduledTask -TaskName AeroFlow-WeatherBatch -Confirm:$false` in PowerShell.
The one-shot `batch` services remain available for manual runs.
Render all profiles without starting services using `docker compose --profile '*' config --quiet`.

### Upgrade an existing PostgreSQL volume

Use the same Compose project name and credentials as the existing deployment. Empty volumes run schema and view initialization, migration 003 and seeding in order. On startup, Compose applies migrations 003 and 004 to both new and existing volumes and checks them before starting database-dependent services. Migration 004 publishes radar snapshot metadata without changing stored data. Both migrations can be reapplied safely.

```bash
docker compose up -d --wait postgres
docker compose exec -T --user postgres postgres sh /opt/aeroflow/event-trigger-migration.sh check
```

To apply it explicitly to a running PostgreSQL container with the updated mounts, run `docker compose exec -T --user postgres postgres sh /opt/aeroflow/event-trigger-migration.sh apply`. Keep the existing `postgres_data` volume. When running from an isolated worktree, pass the original project name with `-p` and its environment file with `--env-file` on both commands.

## Contract entry points

- `contracts/data/entities.schema.json`: the eight canonical entity definitions; V2 reference schemas are alongside it.
- `contracts/events/simulation-event.schema.json` and `topic.yaml`: one event envelope and one Kafka topic.
- `contracts/api/public.openapi.yaml` and `backend/models.py`: public API and WebSocket response shapes.
- `database/seed/airport_layout.json`, `paths.json`, `airlines.json`: versioned reference sources. The existing V2 layout, paths and SVG were not edited.
- `docs/integration.md`: ownership, dictionary, role permissions, lineage, retention, decisions and team split.

Run contract and Compose checks with Python packages `jsonschema` and `PyYAML` installed:

```bash
python3 tests/validate_contracts.py
docker compose config --quiet
```

The simulation event topic is `aeroflow.simulation.events.v1`, keyed by aircraft ID, with one partition and seven-day default retention. The topic script is safe to rerun and sets broker append timestamps for retention; event envelopes retain their UTC simulation timestamps. The producer blocks on delivery and stops with an explicit error after bounded retries. It has no durable local outbox, so a crash during an unacknowledged send may require replay with downstream `event_id` deduplication. The API role reads only published `mart` views; the loader owns writes. Raw/quarantine files are local, and Airflow metadata uses a separate Postgres database/role. See the [integration guide](docs/integration.md) before implementing a consumer or API route.
