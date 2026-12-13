# Analytics facts batch

`run.py` performs an idempotent full rebuild of `analytics.fact_flight` and
`analytics.fact_gate_usage` from `operational.flights`, `operational.aircraft`,
and `curated.flight_events`. A single repeatable-read transaction constructs
temporary source facts, checks their grain and interval constraints, and then
replaces both published facts. If validation or insertion fails, PostgreSQL
rolls back and the prior publication remains available.

Flight rows use arrival `LANDED` or departure `TAKEOFF` as the actual milestone,
and use the airport-local date of the scheduled milestone. The terminal event
determines `COMPLETED` or `CANCELLED`; other lifecycle events mark a flight
`IN_PROGRESS`. Delay minutes are actual minus scheduled time. A recorded
`FLIGHT_DELAYED` or `FLIGHT_CANCELLED` reason is retained; weather is never
inferred from correlation.

Gate intervals begin at `GATE_OCCUPIED` and pair to the next `GATE_RELEASED`
for the same simulation, aircraft and gate, even when the two events reference
different flights. An occupancy with no later release is published with a null
`released_at`. The quality gate rejects missing gates, inverted intervals,
duplicate fact keys, or a flight fact count that differs from planned flights.

Run once from the repository root:

```powershell
docker compose --profile batch run --build --rm analytics-batch
```

Run status and counts are written to `monitoring.pipeline_runs` as
`statistics`, matching the existing backend publication contract. No migration is required; this uses the existing tables
and views.
