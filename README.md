# AeroFlow Intelligence

Shared foundation for a fictional airport data project. The V2 airport SVG, React/Vite frontend and FastAPI `/health` endpoint remain in place. The simulator now generates and publishes its contracted events. Kafka consumption, weather ingestion, analytics jobs and dashboard pages are future work.

## Start the local foundation

1. Copy `.env.example` to `.env` and replace every password and Airflow secret with a local value. Keep `.env` out of Git. Use URL-safe characters for `AEROFLOW_AIRFLOW_PASSWORD`, which appears in an Airflow connection URI.
2. Start the broker, create the single configured topic, then start the remaining services:

```bash
docker compose up -d --wait kafka
docker compose exec -T kafka sh /opt/aeroflow/create-topic.sh
docker compose up --build -d
docker compose ps
curl -fsS http://127.0.0.1:8000/health
```

Open the existing frontend at `http://127.0.0.1:5173`. Ports remain configurable through `.env`. Postgres and Kafka are internal only; the frontend and backend bind to localhost. `docker compose down` stops containers and retains named database, broker and checkpoint volumes. The Postgres image applies `database/migrations/001_schema.sql`, `002_views.sql` and `database/seed/seed.sql` **only when its data volume is empty**. Later migration changes require an explicit database migration step; restarting does not rerun init scripts.

The `streaming` profile provides a Spark 4.1.3 local-mode image and persistent checkpoint mount but has no job yet. The `orchestration` profile provides Airflow 3.3.0 API server, LocalExecutor scheduler, DAG processor and metadata initialization against a separate database; there are no DAGs yet. These profiles are optional and use more memory; Airflow's official Compose guidance recommends at least 4 GB for its stack. To inspect their configuration without starting them:

```bash
docker compose --profile streaming config --quiet
docker compose --profile orchestration config --quiet
```

## Contract entry points

- `contracts/data/entities.schema.json`: the eight canonical entity definitions; V2 reference schemas are alongside it.
- `contracts/events/simulation-event.schema.json` and `topic.yaml`: one event envelope and one Kafka topic.
- `contracts/api/public.openapi.yaml` and `backend/models.py`: future public API and WebSocket response shapes. Only `/health` is served today; no fake production data is returned.
- `database/seed/airport_layout.json`, `paths.json`, `airlines.json`: versioned reference sources. The existing V2 layout, paths and SVG were not edited.
- `docs/integration.md`: ownership, dictionary, role permissions, lineage, retention, decisions and team split.

Run contract and Compose checks with Python packages `jsonschema` and `PyYAML` installed:

```bash
python3 tests/validate_contracts.py
docker compose config --quiet
```

The simulation event topic is `aeroflow.simulation.events.v1`, keyed by aircraft ID, with one partition and seven-day default retention. The topic script is safe to rerun and sets broker append timestamps for retention; event envelopes retain their UTC simulation timestamps. The producer blocks on delivery and stops with an explicit error after bounded retries. It has no durable local outbox, so a crash during an unacknowledged send may require replay with downstream `event_id` deduplication. The API role reads only published `mart` views; the loader owns writes. Raw/quarantine files are local, and Airflow metadata uses a separate Postgres database/role. See the [integration guide](docs/integration.md) before implementing a consumer or API route.
