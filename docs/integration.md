# Foundation integration guide

## Boundaries and ownership

The V2 files `frontend/public/assets/airport.svg`, `database/seed/airport_layout.json`, and `database/seed/paths.json` are unchanged reference assets. `LOCAL_XY` is a 6000×3600 top-left map, not metres or a geographic projection. `airport_viewbox` and `radar_viewbox` are camera windows; `radar_zone` is the provided ellipse. Use `(path_id, variant)` and cumulative waypoint `distance`, with inclusive route-template indices and provided phase markers/resources. The simulator owns movement, scheduling, delays, and atomic runway/gate/ground-resource reservations. It sends events to Kafka only. Streaming later owns accepted records and live read models; batch later owns weather ingestion, quality-gated fact publication and historical analytics. The API reads `mart` views only. React renders published responses; it does not simulate movement. No production data is returned by the API yet.

| Contract | Canonical location | Producer or owner |
| --- | --- | --- |
| Airline, Aircraft, Flight, Tracking, FlightEvent, GateState, WeatherObservation, WeatherRule | `contracts/data/entities.schema.json` `$defs` | Airline/reference seed or streaming/batch; GateState is derived |
| Exact V2 airport layout and path collection | `contracts/data/airport-layout.schema.json`, `contracts/data/paths.schema.json` | Versioned V2 seeds |
| Simulation event envelope and four payload mappings | `contracts/events/simulation-event.schema.json` | Simulator producer, streaming validator |
| One Kafka topic and key/retention policy | `contracts/events/topic.yaml` | Simulator publishes; streaming consumes |
| Public HTTP and WebSocket response shapes | `contracts/api/public.openapi.yaml`, `backend/models.py` | Backend, after mart publication |

Event values are UTF-8 JSON keyed by `aircraft_id`. The producer publishes AIRCRAFT_CREATED then FLIGHT_CREATED before tracking/lifecycle events, uses a monotonic per-run sequence, keeps IDs stable on retries, and publishes each lifecycle transition once. A new run gets a new UUID and globally new aircraft/flight IDs. The nested `FlightEvent.event_type` is the lifecycle subtype. The broker has one partition and seven-day default retention. Producer settings are `acks=all` and idempotence enabled. The topic uses broker `LogAppendTime` for retention, while the envelope retains the UTC simulation timestamp. The consumer is not implemented yet.

The future streaming worker must archive raw records with Kafka partition/offset or event ID, validate before accepting, write invalid records with a reason to `storage/quarantine`, deduplicate by `event_id` and `(simulation_id,sequence)`, and commit durable offsets only after transactional persistence. Missing or reordered sequences are observed, never filled with invented events. Checkpoints remain on the persistent `streaming_checkpoints` volume. Keep event history across restarts; do not reset offsets silently. Accepted archived data may use Parquet if coursework needs it. There is no Schema Registry or second topic.

## Data dictionary and access

| Layer | Tables or published views | Meaning / access |
| --- | --- | --- |
| `operational` | `airport`, `gates`, `paths`, `airlines`, `weather_rules`, `aircraft`, `flights` | Exact seeded geometry and rules; generated identities arrive through Kafka/streaming only. Loader writes; API has no direct access. |
| `staging` | `events`, `weather` | Accepted event envelopes and parsed weather. Event IDs and run sequence are unique. Raw payloads stay in files. Loader writes. |
| `curated` | `aircraft_tracking`, `flight_events`, `weather_observations` | Validated measurements with envelope metadata and cross-entity references. Loader writes. |
| `analytics` | `dim_date`, `dim_airline`, `dim_gate`, `fact_flight`, `fact_gate_usage` | One flight fact per planned flight; one gate interval per `(gate, aircraft, occupied_at)`. Batch writer publishes after a blocking quality gate. |
| `monitoring` | `pipeline_runs` | Processing interval, counts, latest event time and failure message; pipeline observability only. |
| `mart` | `v_radar_aircraft`, `v_gate_state`, `v_flight_details`, `v_flight_track`, `v_weather_current`, `v_weather_history`, `v_airport_overview`, `v_flights`, `v_flight_statistics`, `v_gate_statistics`, `v_pipeline_runs`, `v_airport_layout`, `v_airport_paths` | Published, read-only interfaces. `aeroflow_api` can SELECT only these views. |

`aeroflow_loader` can read/write base application tables but cannot create arbitrary schemas. `aeroflow_api` has only `mart` schema usage and view SELECT. Airflow metadata is a separate database and role on the same Postgres service. The loader should check passenger capacity, flight/aircraft identity, UTC ordering, V2 position/route bounds, and exactly-once entity transitions before upsert; the database also enforces key foreign IDs, core bounds, capacity and path distance. `v_gate_state` reports `CONFLICT` when more than one aircraft is active on a gate, never choosing an arbitrary winner. Radar uses the latest accepted run; EXITED tracks are excluded. The current airport paths view reconstructs the `paths.json` wrapper from versioned V2 constants and exact JSONB path definitions, with no extra geometry table.

The airport's weather point is the Tetouan/Saniat R'mel reference point **35.594444, -5.320000** from the [Moroccan aeronautical information publication](https://siamaroc.onda.ma/eAIP/AD/AD2GMTN.pdf). This is independent of the fictional SVG. The database uses `Africa/Casablanca` for local calendar dates. Timestamps and events are UTC. Weather observations may have null provider fields; a missing active-rule parameter or an observation older than 60 minutes gives `UNKNOWN` risk and operations. The threshold is configurable per database session through `SET aeroflow.weather_max_age_minutes = '60'`. A future simulator must retain the last known hold or hold new movements when decisions are UNKNOWN; it must never stop an aircraft already moving. The four seeded thresholds are explicitly academic, not real aviation limits.

## KPI lineage and publication

For `GET /api/statistics`, the delay rate comes from `curated.flight_events` local LANDED/TAKEOFF milestones, joined to `operational.flights` scheduled local milestone, then `analytics.fact_flight`, `mart.v_flight_statistics`, and the API summary. `delay_minutes = (actual_time - scheduled_time) / 60`; completed flights with delay at least 15 minutes count as delayed. `delay_rate = delayed_completed / completed * 100`, null when no flights completed. Cancellation rate uses scheduled flights as denominator. Weather delay counts only a recorded WEATHER cause, never correlation with an observation. `fact_gate_usage` must pair occupancy and release by aircraft and gate across arrival/departure flight IDs. Gate utilization is the union of occupied intervals clipped to the requested local-date range divided by available gate minutes; overlapping pairs count as conflicts. The analytics batch rebuilds facts through the Airflow interval cutoff, passes a blocking quality gate and publishes atomically. Failed attempts preserve the last publication, and an older interval cannot replace it.

Kafka retains events for seven days by default. Raw/quarantine files, Postgres history and Spark checkpoints have **no automated deletion policy** in this foundation; retain them until a course-approved policy exists. Replaying Kafka must not silently erase them. No MongoDB or duplicate historical CSV source is included until course Parts 1–2 confirm an independent need. The weather batch ingests and archives Open-Meteo Forecast API responses.

## Decisions and team boundaries

1. **V2 reference geometry is immutable in this phase.** SQL stores full layout and exact gate/path objects as JSONB; no regenerated path geometry or map-to-metre conversion is introduced.
2. **One simulation event topic with one envelope.** Four event types share stable run/sequence IDs and one keyed partition for deterministic ordering; derived gate state is a view, not a producer event.
3. **Postgres marts are the API boundary.** Separate loader, mart-reader and Airflow metadata roles prevent the API from reading staging or raw data. No duplicate current-state tables are added.
4. **Unknown weather is explicit.** Missing/stale observations never become NORMAL by default. Operation holds are decisions published for later simulator polling, and WEATHER is a delay cause only after an actual hold causes delay/cancellation.

Foundation contracts and migrations should be reviewed and committed before parallel branches. Member A owns future `simulation/` and `frontend/` work. Member B owns future `pipelines/streaming/`, `database/` migrations and `backend/` read API. Member C, if available, owns future `pipelines/batch/`, `orchestration/`, `monitoring/` and KPI SQL through review. With two members, A/B divide batch work after live integration. Changes to shared IDs, units, payloads or views require team agreement. The detailed FR-01–25 document and any course Parts 1–2 MongoDB/CSV requirement have not been found in this repository; the supplied implementation specification is the foundation authority.
