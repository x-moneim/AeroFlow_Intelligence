\set ON_ERROR_STOP on

BEGIN;
SELECT pg_advisory_xact_lock(173932001, 4);

CREATE OR REPLACE VIEW mart.v_radar_snapshot_metadata AS
SELECT simulation_id,sequence AS last_sequence,timestamp AS updated_at
FROM staging.events
WHERE simulation_id = (
  -- Use the same run selection as v_radar_aircraft and v_gate_state.
  SELECT simulation_id FROM staging.events ORDER BY timestamp DESC,sequence DESC,event_id DESC LIMIT 1
)
ORDER BY sequence DESC LIMIT 1;

GRANT SELECT ON mart.v_radar_snapshot_metadata TO aeroflow_api;
COMMIT;
