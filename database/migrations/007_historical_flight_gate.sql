\set ON_ERROR_STOP on

BEGIN;
SELECT pg_advisory_xact_lock(173932001, 7);

CREATE OR REPLACE VIEW mart.v_flight_details AS
SELECT f.flight_id,to_jsonb(a) AS aircraft,to_jsonb(al) AS airline,
  to_jsonb(f) || jsonb_build_object('gate_id',COALESCE(events.assigned_gate,f.gate_id,track.gate_id,(
    SELECT t.gate_id FROM curated.aircraft_tracking t
    WHERE t.flight_id=f.flight_id AND t.gate_id IS NOT NULL
    ORDER BY t.timestamp DESC,t.sequence DESC,t.event_id DESC LIMIT 1
  ))) AS flight,
  CASE WHEN events.cancelled_at IS NOT NULL THEN 'CANCELLED'
       WHEN (CASE WHEN f.direction='ARRIVAL' THEN events.actual_arrival ELSE events.actual_departure END) IS NOT NULL THEN 'COMPLETED'
       WHEN events.event_count>0 THEN 'IN_PROGRESS' ELSE 'SCHEDULED' END AS status,
  CASE WHEN events.cancelled_at IS NOT NULL THEN 'UNKNOWN'
       WHEN EXTRACT(EPOCH FROM (COALESCE(events.actual_arrival,events.actual_departure,estimate.estimated_time) - local_time.scheduled_time))/60 >= 15 THEN 'DELAYED'
       ELSE 'ON_TIME' END AS delay_status,
  CASE WHEN events.cancelled_at IS NOT NULL THEN NULL
       ELSE EXTRACT(EPOCH FROM (COALESCE(events.actual_arrival,events.actual_departure,estimate.estimated_time) - local_time.scheduled_time))/60 END AS delay_minutes,
  estimate.estimated_time,events.actual_arrival,events.actual_departure,
  (to_jsonb(track) - 'event_id' - 'simulation_id' - 'sequence') AS tracking
FROM operational.flights f
JOIN operational.aircraft a USING (aircraft_id)
JOIN operational.airlines al USING (airline_id)
CROSS JOIN LATERAL (SELECT CASE WHEN f.direction='ARRIVAL' THEN f.scheduled_arrival ELSE f.scheduled_departure END AS scheduled_time) local_time
LEFT JOIN LATERAL (
  SELECT count(*) AS event_count,
    min(timestamp) FILTER (WHERE event_type='LANDED' AND f.direction='ARRIVAL') AS actual_arrival,
    min(timestamp) FILTER (WHERE event_type='TAKEOFF' AND f.direction='DEPARTURE') AS actual_departure,
    min(timestamp) FILTER (WHERE event_type='FLIGHT_CANCELLED') AS cancelled_at,
    -- A release records the departure flight's gate even after the stand is free.
    (array_agg(gate_id ORDER BY timestamp DESC,sequence DESC,event_id DESC)
      FILTER (WHERE gate_id IS NOT NULL AND event_type IN (
        'GATE_RESERVED','GATE_OCCUPIED','GATE_RELEASED',
        'RADAR_ENTERED','LANDED','BOARDING_STARTED','TAKEOFF','RADAR_EXITED'
      )))[1] AS assigned_gate
  FROM curated.flight_events WHERE flight_id=f.flight_id
) events ON true
LEFT JOIN LATERAL (
  SELECT COALESCE((SELECT estimated_time FROM curated.flight_events
    WHERE flight_id=f.flight_id AND event_type='FLIGHT_ESTIMATE_UPDATED'
    ORDER BY timestamp DESC,sequence DESC LIMIT 1),local_time.scheduled_time) AS estimated_time
) estimate ON true
LEFT JOIN LATERAL (
  SELECT * FROM curated.aircraft_tracking WHERE flight_id=f.flight_id
  ORDER BY timestamp DESC,sequence DESC LIMIT 1
) track ON true;

COMMENT ON VIEW mart.v_flight_details IS 'aeroflow:007_historical_flight_gate';
COMMIT;
