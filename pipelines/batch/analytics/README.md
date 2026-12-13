# Analytics facts batch

`run.py` performs an idempotent full rebuild of `analytics.fact_flight` and
`analytics.fact_gate_usage` from `operational.flights`, `operational.aircraft`,
and `curated.flight_events`. Each build uses a repeatable-read snapshot up to
the exclusive interval end. The interval start is recorded as run metadata.
Flight creation events determine which flights were known by the cutoff.
For rows without a creation event, the local scheduled milestone is the fallback.

Flight rows use arrival `LANDED` or departure `TAKEOFF` as the actual milestone,
and use the airport-local date of the scheduled milestone. The terminal event
determines `COMPLETED` or `CANCELLED`; other lifecycle events mark a flight
`IN_PROGRESS`. Delay minutes are actual minus scheduled time. The delay cause
comes from `FLIGHT_DELAYED`, using the latest recorded reason before completion.
A cancelled flight uses the reason from its terminal `FLIGHT_CANCELLED` event.

Gate intervals begin at `GATE_OCCUPIED` and pair to the next `GATE_RELEASED`
for the same simulation, aircraft and gate, even when the two events reference
different flights. An occupancy with no later release is published with a null
`released_at`. The quality gate rejects missing gates, inverted intervals,
duplicate fact keys, or a flight fact count that differs from planned flights.

Run once from the repository root using the current time as the cutoff.

```bash
docker compose --profile batch run --build --rm analytics-batch
```

For an explicit interval, pass both ISO 8601 bounds with time zone offsets.

```bash
docker compose --profile batch run --rm analytics-batch \
  --interval-start 2026-12-12T12:05:00Z --interval-end 2026-12-12T12:35:00Z
```

The `analytics_refresh` Airflow DAG runs at :05 and :35 UTC. A rerun of the
same interval rebuilds the same facts for unchanged input and can incorporate
late events before its cutoff. A run older than the latest successful
publication skips the rebuild and records success with zero processed facts.

The publication and its success record commit together. If the quality gate or
write fails, the previous facts remain available and the failed attempt is
recorded with its interval and available quality counts. Runs use the existing
`statistics` identifier in `monitoring.pipeline_runs`. The publication lock
also lets the next attempt mark an interrupted attempt as failed.
