# AeroFlow integration guide

## Data flow and component ownership

| Component | Owns | Published handoff |
| --- | --- | --- |
| Python simulator | Flight generation, V2 path movement, resources, gate reservations, lifecycle and delay attribution | Versioned simulation events to Kafka. Reads only the operation decisions from the public weather response. |
| Kafka and Spark Structured Streaming | Broker retention, raw and quarantine archives, event validation, deduplication, transactional persistence and progress | Accepted events, generated entities and curated tracking and lifecycle records in PostgreSQL. |
| Weather batch | Open-Meteo extraction, raw responses, normalization, validation and upserts | Observations in PostgreSQL. Published views evaluate academic risk rules and operation decisions. |
| Analytics batch | Periodic flight and gate facts and the publication quality gate | Updated analytics facts and a successful run record in one transaction. |
| Airflow | DAG schedules, task retries and run intervals | Invokes the same batch programs used for one-shot runs. Its metadata stays in the separate `aeroflow_airflow` database. |
| PostgreSQL and FastAPI | Data integrity, published read models, typed REST and WebSocket responses, and runtime weather enforcement | Published reads use read-only, repeatable-read transactions. The enforcement API reads and updates its own stored boolean. |
| React | Airport views, controls, filters and rendering | Vite proxies browser requests to FastAPI. The UI interpolates between published radar positions along V2 waypoints. |

The simulator sends UTF-8 JSON to one Kafka topic, keyed by `aircraft_id`. `AIRCRAFT_CREATED` and `FLIGHT_CREATED` precede dependent position and lifecycle events. A restart creates a new simulation UUID and globally distinct aircraft and flight IDs. The event envelope carries the simulation UUID, stable event UUID, increasing per-run sequence and UTC event time. Kafka uses broker `LogAppendTime` for retention. The event-time field remains available for analytics.

Spark archives each delivery before parsing it, then validates the envelope, payload and key. Accepted events reach `staging.events`. The streaming writer creates operational aircraft and flights and inserts curated tracking or lifecycle rows in the same microbatch transaction. A rejected record gets an archive entry with its reason. SQL derives gate state and current aircraft from accepted records. The backend reads gate state, visible aircraft and watermark metadata in one snapshot. All three views select the same current run by latest event timestamp, with sequence and event ID tie-breakers. The watermark is the highest accepted sequence in that run and its event timestamp. It includes lifecycle and creation events and remains available after the last aircraft exits. Before any accepted events, the three metadata fields are null and seeded gates are available.

The weather batch archives each Open-Meteo response body and writes valid observations to staging and curated tables keyed by airport and source time. The latest observation supplies current weather. Missing values for active rule parameters yield `UNKNOWN`, as do missing or stale observations. `CRITICAL` rules hold their matching directions and `WARNING` rules report risk without a hold. With enforcement enabled, the simulator checks decisions before entry and before departure from a gate. Aircraft already moving continue on their paths. The poller starts with `UNKNOWN` and retains the last known value per direction if the feed reports `UNKNOWN` or the request fails. The same poller independently fetches the persisted enforcement setting. While enforcement is disabled, it keeps fetching weather decisions and the simulator allows weather-restricted movements subject to resource locks. Only enabled ticks can accrue weather hold time or emit new `WEATHER` delay reasons. See the [academic review](#gaps-and-limitations) for the fallback policy difference.

The V2 SVG and seeds use `LOCAL_XY` with a 6000 × 3600 top-left coordinate system. Heading is clockwise in degrees with zero pointing up. Cumulative path distances and coordinates use map units. Speed and altitude are simulated values in km/h and metres. Route indices are inclusive. The fictional map uses the Tetouan/Saniat R'mel weather reference point (35.594444, −5.320000). Event and observation timestamps are UTC. Airport-local calendar filters use `Africa/Casablanca` by default. [Airport geometry](airport/README.md), [seed SQL](../database/seed/seed.sql), [aeronautical reference](https://siamaroc.onda.ma/eAIP/AD/AD2GMTN.pdf).

## Contracts and governance

| Interface | Source of truth | Owner |
| --- | --- | --- |
| Canonical entities | [JSON Schema definitions](../contracts/data/entities.schema.json) and [examples](../contracts/examples/entities.json) | Simulator for generated payloads, streaming and batch for validated data, backend and UI for published shapes |
| V2 reference data | [Layout schema](../contracts/data/airport-layout.schema.json), [path schema](../contracts/data/paths.schema.json), [seeds](../database/seed/) and [SVG](../frontend/public/assets/airport.svg) | Versioned airport reference assets |
| Event envelope and transport | [Event schema](../contracts/events/simulation-event.schema.json), [examples](../contracts/examples/events.json) and [topic contract](../contracts/events/topic.yaml) | Simulator and streaming pipeline |
| Database and public reads | [Migrations](../database/migrations/), [OpenAPI](../contracts/api/public.openapi.yaml) and [response models](../backend/models.py) | Database and backend, with frontend as consumer |

The repository tracks contracts, reference seeds, dependencies and database migrations. The component owners above describe responsibility for data exchanged across boundaries. The original team split and review expectations remain in the [implementation specification](AeroFlow_Implementation_Spec.md#implementation-order--team-split). Open-Meteo source attribution is documented with the [weather job](../pipelines/batch/weather/README.md).

PostgreSQL grants `aeroflow_loader` read/write access to pipeline tables and `aeroflow_api` SELECT access to published `mart` views. The API role can also read and update `operational.weather_enforcement.enabled`. Airflow uses its own metadata database and role and a local admin login. PostgreSQL and Kafka remain on the Compose network, and the three published host ports bind to loopback. The application REST and WebSocket endpoints are open to local clients, and Kafka's internal listener uses plaintext. Keep credentials and Airflow secrets in the local environment file.

## Data dictionary

Exact column types, constraints and grants are in [schema migration 001](../database/migrations/001_schema.sql), [views and grants in 002](../database/migrations/002_views.sql), the [curated trigger guard in 003](../database/migrations/003_event_entity_trigger_guard.sql) and [snapshot metadata in 004](../database/migrations/004_radar_snapshot_watermark.sql). Nullable fields below describe missing or inapplicable data.

| Relation | Grain and key | Fields and meaning | Producer |
| --- | --- | --- | --- |
| `operational.airport` | One airport per `airport_id` | `layout` JSONB, `timezone`, `weather_latitude` and `weather_longitude` in degrees | Seed |
| `operational.gates` | One gate per `gate_id` | `airport_id` FK, V2 `definition` JSONB | Seed |
| `operational.paths` | One path per `(path_id, variant)` | V2 `definition` JSONB with waypoints, markers and resources | Seed |
| `operational.airlines` | One airline per `airline_id` | `name`, unique `code` and `country` | Seed |
| `operational.weather_rules` | One rule per `rule_id` | `weather_parameter`, `operator`, `threshold` in that parameter's unit, `severity`, `direction`, `is_active` | Seed |
| `operational.aircraft` | One aircraft per `aircraft_id` | `airline_id` FK, unique `registration`, `model` and `passenger_capacity` | Streaming |
| `operational.flights` | One flight per `flight_id` | `aircraft_id` FK, `flight_number`, `direction`, `origin_airport`, `destination_airport`, scheduled UTC departure and arrival, optional `gate_id` FK and `passenger_count` | Streaming |
| `staging.events` | One accepted envelope per `event_id`, also unique on `(simulation_id, sequence)` | `schema_version`, simulation UUID, per-run `sequence`, `event_type`, UTC `timestamp` and original `data` JSONB | Streaming |
| `staging.weather` and `curated.weather_observations` | One observation per `(airport_id, timestamp)` in each layer | Nullable `temperature_c`, `wind_speed_kmh`, `wind_direction_deg`, `visibility_km`, `precipitation_mm`, `humidity_pct` and `weather_condition`. The timestamp is UTC source time. | Weather batch |
| `curated.aircraft_tracking` | One position update per `event_id` FK | Simulation UUID, sequence, UTC timestamp, aircraft and flight FKs, `x`/`y` in map units, `heading_deg`, `altitude_m`, `speed_kmh`, `flight_phase` and `on_ground`. Path ID, variant, cumulative distance and gate are nullable. | Streaming |
| `curated.flight_events` | One lifecycle event per `event_id` FK | Simulation UUID, sequence, UTC timestamp, aircraft and flight FKs, lifecycle `event_type` and nullable `gate_id`, `reason` and `estimated_time` | Streaming |
| `analytics.dim_date`, `analytics.dim_airline`, `analytics.dim_gate` | One row per local `date`, `airline_id` or `gate_id` respectively | Local scheduled date and reference IDs for fact joins. Airline dimension also stores `name` and `code`. | Batch, with airline and gate seeds |
| `analytics.fact_flight` | One scheduled flight per `flight_id` FK | `date` of local scheduled milestone, `airline_id`, `direction`, `scheduled_time`, `status` and nullable `actual_time`, `delay_minutes` and `reason` | Analytics batch |
| `analytics.fact_gate_usage` | One occupancy per `(gate_id, aircraft_id, occupied_at)` | `airline_id` and nullable `released_at`, in UTC. Occupancy and release pair by simulation, aircraft and gate across arrival/departure flight IDs. | Analytics batch |
| `monitoring.pipeline_runs` | One recorded run per `run_id` | `pipeline_name`, `interval_start`, `interval_end`, `started_at`, nullable `finished_at`, `status`, processed/rejected/duplicate counts, nullable `latest_event_at` and `error_message` | Streaming and batch jobs |

| Published mart views | API use |
| --- | --- |
| `v_airport_layout`, `v_airport_paths` | V2 layout and path collection, including wrapper metadata |
| `v_radar_aircraft`, `v_radar_snapshot_metadata`, `v_gate_state` | Current run's latest visible position per aircraft, watermark and gate states. Latest `EXITED` aircraft are filtered out. Conflicting assignments are shown as `CONFLICT`. |
| `v_flight_details`, `v_flights`, `v_flight_track` | Flight details and lists, plus recorded points. The API builds planned routes from V2 data and clips returned actual track points to the radar zone. |
| `v_weather_current`, `v_weather_history` | Observations, rule results and operation decisions |
| `v_airport_overview` | Live aircraft and gate counts, scheduled arrivals and departures by local scheduled date, and actual movements by local date of the earliest accepted `LANDED` or `TAKEOFF` event per flight |
| `v_flight_statistics`, `v_gate_statistics`, `v_pipeline_runs` | Historical fact grain and publication metadata for filtered KPI queries |

The streaming raw and quarantine trees are `storage/{raw,quarantine}/simulation-events-v1/topic=<topic>/partition=<partition>/<offset>.json` under the configured archive root. Raw files carry Kafka coordinates, broker time/type and base64-encoded key and value. Quarantine adds the rejection reason. Weather uses `storage/raw/weather/open-meteo-<run-id>-<airport-id>.json` and `storage/quarantine/weather/weather-<run-id>.json`. A rejection record links to its raw body when one was fetched. Spark progress lives on `streaming_checkpoints` at `/checkpoints/simulation-events-v1`.

## KPI lineage for delay rate

1. The simulator publishes `FLIGHT_CREATED` with the scheduled arrival/departure timestamps and publishes `LANDED` or `TAKEOFF` as a lifecycle event with the actual timestamp. The stream archives the deliveries and validates both identifiers and event data.
2. The streaming writer stores accepted envelopes in `staging.events`, the schedule in `operational.flights` and the actual milestone in `curated.flight_events`. `event_id` links the lifecycle row to the envelope, and `flight_id` links it to the schedule.
3. `analytics_refresh` invokes the [analytics batch](../pipelines/batch/analytics/run.py) through its exclusive interval end. For each applicable flight, it uses `LANDED` for arrivals or `TAKEOFF` for departures, with a terminal cancellation taking precedence when ordered later. `delay_minutes` is actual minus scheduled in minutes. The fact grain is one row per flight. The job validates and publishes `analytics.fact_flight` and `analytics.fact_gate_usage` atomically with the success record.
4. FastAPI reads `mart.v_flight_statistics` and the latest successful `statistics` run from `mart.v_pipeline_runs`. It selects flights by inclusive local scheduled dates and optional airline. A completed flight with an actual delay of at least 15 minutes counts as delayed. `summary.delay_rate` is `100 × delayed completed flights / completed flights`. It is null when there are no completions or any selected completion lacks a measured delay.
5. Airport Statistics renders the percentage from `GET /api/statistics` in Flight performance. The same calculation applies to airline rows. A recorded `WEATHER` reason drives a separate weather impact measure. Weather observations alone do not supply a delay cause. [API aggregation](../backend/repositories/statistics.py), [response calculation](../backend/services/statistics.py), [UI](../frontend/src/pages/AirportStatistics/components/StatisticsKpis.jsx).

## Failure recovery and reruns

| Scenario | Recovery and evidence to inspect |
| --- | --- |
| Bad simulation record or duplicate delivery | Check the raw file and any matching quarantine file by topic, partition and offset. Identical event reuse counts as a duplicate without a new staging row. Identity conflicts and unseen sequences below the per-run high watermark are rejected. Gaps above the watermark are logged and accepted as gaps. |
| Spark stops before progress is committed | Inspect streaming logs, PostgreSQL and filesystem availability, then restart the worker with `docker compose up -d streaming` under the same project name. Use the original broker, checkpoint volume and raw/quarantine root. Spark resumes from its checkpoint and may replay the last microbatch. Archive writes verify immutable content on replay. Successful row writes and counts commit together. A deterministic ID from the Kafka offsets lets replay of a committed batch reuse its recorded counts. |
| Weather request fails or has no eligible fresh observations | Read the run error and archive/quarantine details. If there are no fresh accepted observations, the attempt fails and previously stored weather remains available. It can still age into `UNKNOWN`. Once the provider is reachable, retry the original run if the interval remains within the provider's rolling history window. |
| Analytics quality gate or write fails | Inspect the failed `statistics` row and correct the invalid source input. Facts remain at the last valid publication. For Airflow, clear the failed task in the original DAG run or let its configured retry proceed. For a one-shot run, use the same explicit start and end options. |
| Older or interrupted analytics run | An older cutoff cannot replace a newer successful publication. Same-interval analytics rebuilds the facts, so unchanged inputs produce the same KPIs and late observations can change them. When another analytics attempt obtains the publication lock, it marks old `RUNNING` attempts failed. |

Airflow supplies interval bounds from the original run. A manually triggered run without a data interval uses its `run_after` timestamp. The weather job uses the earlier of the interval end and fetch time, with upserts by airport and source timestamp. The analytics job rebuilds through the exclusive interval end and records the start for monitoring. Each weather attempt fetches the provider again, so the same interval can return revised data or lack older history. Keep all existing volumes and checkpoints during retries. If the required Kafka offsets have expired, the stream fails with data-loss checking enabled. Automatic restoration from archived files is outside the current implementation.

Use `monitoring.pipeline_runs` for per-attempt status, interval, freshness and counts. The identifiers are `simulation-events-v1`, `weather-batch-v1` and `statistics`. Streaming successful counts distinguish accepted, rejected and duplicate deliveries. Weather `processed_count` includes accepted upserts that encounter an existing key, so `duplicate_count` is a subset. Analytics `processed_count` counts published fact rows. Consult Compose logs, Airflow task logs and matching archives for details. A hard kill can leave a `RUNNING` row until recovery. Restarting the same streaming batch updates its deterministic run record.

## Retention and cost

Kafka retains data for seven days by default. Raw files, quarantine, PostgreSQL history, Airflow logs and checkpoints have no automated expiry. Keep the archive path aligned with the Kafka and checkpoint volumes. Monitor disk usage and agree on an archive or purge policy before removing data. Synthetic flight data and public weather observations are the source inputs.

The stack uses one Kafka broker, local Spark with two worker threads and one PostgreSQL instance for the application and Airflow metadata databases. The batch profile provides on-demand runs when scheduler availability is unnecessary. There is one raw file per delivered Kafka offset, including duplicates, plus quarantine files for rejects. For local sizing, measure archive and volume growth and use `docker stats --no-stream` while the appropriate profiles run. Tracking volume grows with the number of active aircraft and inverse tick interval. Analytics full rebuild cost grows with history, and each connected WebSocket client polls the database for full snapshots. The repository has no monetary cost measurements or production capacity benchmark.

## Architecture decision records

### ADR 01 — Preserve the V2 airport reference

**Accepted.** The simulator, API and map need the same coordinates and route semantics. Keep the original V2 SVG and JSON seeds as versioned assets, with full layout and path/gate definitions in PostgreSQL JSONB. Use waypoint indices, phase markers and shared resources to drive movement. This preserves a single geometry definition and ties all consumers to the V2 schema and units. [Reference assets](airport/README.md), [seed SQL](../database/seed/seed.sql).

### ADR 02 — Use one versioned simulation event stream

**Accepted.** Creation must precede tracking and lifecycle events, and retries must preserve identity. Use one single-partition topic keyed by aircraft, one versioned envelope and separate event and per-run sequence identities. Archive by Kafka coordinates and deduplicate at the sink. A single partition makes ordering straightforward for this workload and bounds Kafka parallelism. Producer retry and sink idempotence protect event identity across retries. Kafka and PostgreSQL do not share a distributed transaction. [Topic contract](../contracts/events/topic.yaml), [streaming writer](../pipelines/streaming/database_writer.py).

### ADR 03 — Publish through PostgreSQL marts

**Accepted.** The web clients need a stable read contract while validation and fact computation remain independent of rendering. Publish live SQL views and quality-gated historical facts. FastAPI uses the mart reader role and exposes REST and full WebSocket snapshots. On reconnect the server sends a fresh snapshot. This avoids duplicate state tables and keeps private schemas behind the API, at the cost of per-connection database polling and possible coalescing between snapshots. [View migrations](../database/migrations/), [WebSocket route](../backend/routes/live.py).

### ADR 04 — Publish explicit weather decisions

**Accepted.** Open-Meteo fields may be unavailable or stale, and operation decisions must be visible without coupling movement to provider measurements. Batch-load observations, evaluate versioned academic rules in published views and have the simulator poll per-direction decisions. The API exposes `UNKNOWN` and distinguishes projected exposure from recorded weather impact. The simulator applies known holds before new movement and tracks hold time for delay attribution. The current last-known fallback behavior is listed below. [Weather views](../database/migrations/002_views.sql), [poller](../simulation/weather_decisions.py), [movement engine](../simulation/movement_engine.py).

## Academic review

| Requirement area in the repository specification | Coverage |
| --- | --- |
| Collect, Ingest, Store, Compute and Consume | Simulator and weather source, Kafka/Spark and batch ingestion, file and PostgreSQL layers, live views and batch facts, REST/WebSocket and React. |
| Batch, streaming, API ingestion and decoupling | Running Kafka/Spark path and independent weather and analytics jobs. Versioned JSON Schema and OpenAPI define the handoffs. Compose images and direct Python dependencies are versioned, and the frontend uses a lockfile. |
| Quality, idempotence, orchestration and recovery | Contract and database checks, quarantine, key-based deduplication, checkpoint replay, blocking analytics gate and independent Airflow DAGs. |
| Security, governance, metadata, lineage and observability | Local service boundaries and database grants, versioned contracts and ownership, run metadata and logs, dictionary, ADRs and delay-rate lineage in this guide. |
| Retention and cost | Configured Kafka retention, documented local archive behavior and resource sizing approach. |
| Live Radar (`/`) | Airport and radar views, moving aircraft, selectable list and map, flight details, planned and recorded tracks, gate/connection state and full snapshots on reconnect. |
| Weather Intelligence (`/weather`) | Current observations, risk, arrivals/departures decisions, triggered rules, potential exposure, 24-hour trends and recorded weather impact. |
| Airport Overview (`/overview`) | Live operational KPIs and gate statuses, conflict alerts, arrivals/departures and date, airline and status filters. |
| Airport Statistics (`/statistics`) | Historical KPIs, daily and hourly traffic, airline rankings, gate utilization, delay causes and recorded weather impact, with date and airline filters. |

Phase 9.8 verified the isolated Docker stack, both startup migrations, the full Kafka-to-API path and all four pages in Chromium. Its resulting implementation is commit `d7dc369`. Of 661 Kafka deliveries, 658 were accepted, two were quarantined and one was a duplicate. The checks covered process crash recovery and committed microbatch replay, real Open-Meteo ingestion, same-interval Airflow reruns, analytics quality-gate failure and recovery, weather holds and recorded delay attribution, radar lifecycle watermarks and WebSocket reconnection. The final browser smoke test reported no console or API errors. The [demonstration](demo.md) reuses these scenarios and evidence.

### Gaps and limitations

- **Confirmed requirement gap.** The implementation specification calls for holding new movements when weather becomes `UNKNOWN` and no prior hold exists. The poller retains a previous `ALLOWED` as well as a previous `ON_HOLD`. Phase 9.8 verified a cold `UNKNOWN` and retention of an existing hold. The `ALLOWED` → `UNKNOWN` difference was found by reading the poller. [Specification](AeroFlow_Implementation_Spec.md#scope-and-architecture), [poller](../simulation/weather_decisions.py).
- **Unavailable course material.** The standalone FR-01–25 and course Parts 1–2 materials are absent from the repository. Coverage is assessed against the implementation specification available here. Item-by-item FR sign-off and any separate MongoDB, CSV or optional Parquet deliverable cannot be established from these sources.
- **Scope limits.** Cancellation and estimate update events have contract and downstream support. The bundled simulator does not generate them. Archive cleanup, recovery after host or disk loss, and production-scale load and cost were outside Phase 9.8 verification. The producer has no durable local outbox for unacknowledged events.
