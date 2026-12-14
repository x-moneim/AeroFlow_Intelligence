# Academic demonstration

Run from the repository root in Bash. Use a separate Compose project, fresh volumes and a separate archive root for the failure exercise. The fixture deliberately inserts a bad source row. Use it only in the isolated demo database.

## Show normal operation

Set a unique project name and unused host ports before following the [startup commands](../README.md#start-with-live-data). These example ports can be changed together.

```bash
export COMPOSE_PROJECT_NAME="aeroflow-demo-$(date -u +%Y%m%d%H%M%S)"
export AEROFLOW_STORAGE_ROOT="$(mktemp -d)"
export FRONTEND_PORT=15174 BACKEND_PORT=18000 AIRFLOW_PORT=18081
export VITE_API_BASE_URL="http://127.0.0.1:$BACKEND_PORT"
```

1. Open Live Radar once the simulator has received an `ALLOWED` arrival decision. Select a moving aircraft from the list and inspect its flight details, planned route and recorded track. Open Operations to show gate state and the update time. Inspect `/api/radar/aircraft` and `/ws/live` in the browser Network panel to show the same snapshot shape and per-run watermark.
2. Show the real current observation and 24-hour charts in Weather Intelligence. Point out the published operation decisions. In Airport Overview, switch between arrivals and departures and apply a filter.
3. Wait for a completed lifecycle and run the analytics batch. On Airport Statistics, filter by a local date and an airline. Trace Delay rate to the documented KPI lineage. If showing Airflow, display both DAGs and their intervals. Keep `analytics_refresh` paused for the controlled one-shot exercise so a newer scheduled run cannot supersede the demonstration cutoff.

## Fail the quality gate, recover the same interval

Pause new simulator events with `docker compose stop simulation` and let streaming drain. Confirm a `GATE_OCCUPIED` event is present. Use the same interval bounds for every attempt below.

```bash
demo_sql() {
  if [[ "${COMPOSE_PROJECT_NAME:-}" != aeroflow-demo-* ]]; then
    printf 'Set the isolated demonstration project name first.\n' >&2
    return 1
  fi
  docker compose exec -T --user postgres postgres \
    psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d aeroflow "$@"
}

demo_sql -c "SELECT count(*) FROM curated.flight_events WHERE event_type='GATE_OCCUPIED'"

IFS='|' read -r START END < <(demo_sql <<'SQL'
SELECT to_char((now() - interval '30 minutes') AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
       to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"');
SQL
)

analytics() {
  docker compose --profile batch run --rm analytics-batch \
    --interval-start "$START" --interval-end "$END"
}

fact_digest() {
  demo_sql <<'SQL'
SELECT count(*), md5(string_agg(row_to_json(f)::text, ',' ORDER BY flight_id))
FROM analytics.fact_flight f;
SELECT count(*), md5(string_agg(row_to_json(g)::text, ',' ORDER BY gate_id,aircraft_id,occupied_at))
FROM analytics.fact_gate_usage g;
SQL
}

analytics
BASELINE=$(fact_digest)
printf '%s\n' "$BASELINE"
```

Insert a copy of one prior occupied-gate event with the gate missing. The fixture reuses the matching flight and aircraft, assigns fresh event and simulation IDs, and uses a timestamp before the cutoff. The analytics quality gate is responsible for rejecting this source row.

```bash
BAD_EVENT=$(demo_sql -v cutoff="$END" <<'SQL'
WITH bad AS (
  SELECT gen_random_uuid() AS event_id, gen_random_uuid() AS simulation_id,
         e.timestamp, e.aircraft_id, e.flight_id,
         jsonb_set(s.data, '{gate_id}', 'null') AS data
  FROM curated.flight_events e JOIN staging.events s USING (event_id)
  WHERE e.event_type = 'GATE_OCCUPIED' AND e.timestamp < :'cutoff'::timestamptz
  ORDER BY e.timestamp, e.event_id LIMIT 1
), staged AS (
  INSERT INTO staging.events (schema_version, simulation_id, event_id, sequence, event_type, timestamp, data)
  SELECT '1.0', simulation_id, event_id, 1, 'FLIGHT_EVENT', timestamp, data
  FROM bad RETURNING event_id
)
INSERT INTO curated.flight_events (event_id, simulation_id, sequence, timestamp, aircraft_id, flight_id, event_type)
SELECT bad.event_id, simulation_id, 1, timestamp, aircraft_id, flight_id, 'GATE_OCCUPIED'
FROM bad JOIN staged USING (event_id)
RETURNING event_id;
SQL
)
printf 'Demo fixture %s\n' "$BAD_EVENT"
```

Continue only if the fixture command returns a UUID. Run `analytics` again. Expect a nonzero exit and a `gate interval quality gate failed` error. Compare `fact_digest` with `BASELINE` and show the failed run in monitoring. Remove only the fixture, then run the same interval twice successfully.

```bash
demo_sql -v bad_event="$BAD_EVENT" <<'SQL'
BEGIN;
DELETE FROM curated.flight_events WHERE event_id=:'bad_event'::uuid;
DELETE FROM staging.events WHERE event_id=:'bad_event'::uuid;
COMMIT;
SQL

analytics
test "$(fact_digest)" = "$BASELINE"
analytics
test "$(fact_digest)" = "$BASELINE"
demo_sql -v cutoff="$END" <<'SQL'
SELECT status, processed_count, rejected_count, duplicate_count, interval_end, error_message
FROM monitoring.pipeline_runs
WHERE pipeline_name = 'statistics' AND interval_end = :'cutoff'::timestamptz
ORDER BY started_at;
SQL
```

The matching counts and digests demonstrate that the failed attempt preserved the published facts and both corrected reruns rebuilt the same facts without adding duplicates. In Airflow, the equivalent recovery uses the task retry or clears that task in the original DAG run to preserve its interval. Show the streaming archive and the `simulation-events-v1` monitoring counters to explain event-level deduplication. Phase 9.8 also killed Spark after durable archive writes and before database commit, resumed the checkpoint and replayed a committed microbatch from a copy. The replay preserved database, archive and monitoring digests. [Recovery and evidence](integration.md#failure-recovery-and-reruns).

Stop the demo with `docker compose --profile '*' stop`. Keep its volumes, checkpoints and archives for inspection.
