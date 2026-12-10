\set ON_ERROR_STOP on
-- Published interfaces only. API role receives SELECT on these views, never base tables.
CREATE OR REPLACE VIEW mart.v_airport_layout AS
SELECT airport_id,layout FROM operational.airport;
CREATE OR REPLACE VIEW mart.v_airport_paths AS
SELECT a.airport_id,
       jsonb_build_object('schema_version','2.0','coordinate_system','LOCAL_XY',
         'max_waypoint_spacing',7,'paths',
         COALESCE((SELECT jsonb_agg(definition ORDER BY path_id,variant) FROM operational.paths),'[]'::jsonb)) AS paths
FROM operational.airport a;

CREATE OR REPLACE VIEW mart.v_radar_aircraft AS
WITH current_run AS (
  SELECT simulation_id FROM staging.events ORDER BY timestamp DESC,sequence DESC,event_id DESC LIMIT 1
), latest AS (
  SELECT DISTINCT ON (t.aircraft_id) t.*
  FROM curated.aircraft_tracking t JOIN current_run r USING (simulation_id)
  ORDER BY t.aircraft_id,t.timestamp DESC,t.sequence DESC
)
SELECT simulation_id,aircraft_id,flight_id,x,y,heading_deg,altitude_m,speed_kmh,
       flight_phase,on_ground,path_id,path_variant,path_distance,gate_id,timestamp
FROM latest WHERE flight_phase <> 'EXITED';

CREATE OR REPLACE VIEW mart.v_gate_state AS
WITH current_run AS (
  SELECT simulation_id FROM staging.events ORDER BY timestamp DESC,sequence DESC,event_id DESC LIMIT 1
), activity AS (
  SELECT e.* FROM curated.flight_events e JOIN current_run r USING (simulation_id)
  WHERE e.gate_id IS NOT NULL AND e.event_type IN ('GATE_RESERVED','GATE_OCCUPIED','GATE_RELEASED')
), latest AS (
  SELECT DISTINCT ON (gate_id,aircraft_id) * FROM activity
  ORDER BY gate_id,aircraft_id,timestamp DESC,sequence DESC
), active AS (
  SELECT l.*,
    (SELECT min(a.timestamp) FROM activity a WHERE a.gate_id=l.gate_id AND a.aircraft_id=l.aircraft_id
      AND a.event_type='GATE_RESERVED' AND a.timestamp<=l.timestamp) AS reserved_at,
    (SELECT min(a.timestamp) FROM activity a WHERE a.gate_id=l.gate_id AND a.aircraft_id=l.aircraft_id
      AND a.event_type='GATE_OCCUPIED' AND a.timestamp<=l.timestamp) AS occupied_at
  FROM latest l WHERE l.event_type <> 'GATE_RELEASED'
), summary AS (
  SELECT gate_id,count(*) AS active_count,
    count(*) FILTER (WHERE event_type='GATE_OCCUPIED') AS occupied_count,
    max(aircraft_id) AS aircraft_id,max(flight_id) AS flight_id,
    max(reserved_at) AS reserved_at,max(occupied_at) AS occupied_at
  FROM active GROUP BY gate_id
)
SELECT g.gate_id,
  CASE WHEN s.active_count>1 THEN 'CONFLICT'
       WHEN s.occupied_count>0 THEN 'OCCUPIED'
       WHEN s.active_count>0 THEN 'RESERVED' ELSE 'AVAILABLE' END AS status,
  CASE WHEN s.active_count=1 THEN s.aircraft_id END AS aircraft_id,
  CASE WHEN s.active_count=1 THEN s.flight_id END AS flight_id,
  CASE WHEN s.active_count=1 THEN s.reserved_at END AS reserved_at,
  CASE WHEN s.active_count=1 THEN s.occupied_at END AS occupied_at
FROM operational.gates g LEFT JOIN summary s USING (gate_id);

CREATE OR REPLACE VIEW mart.v_flight_details AS
SELECT f.flight_id,to_jsonb(a) AS aircraft,to_jsonb(al) AS airline,to_jsonb(f) AS flight,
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
    min(timestamp) FILTER (WHERE event_type='FLIGHT_CANCELLED') AS cancelled_at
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

CREATE OR REPLACE VIEW mart.v_flight_track AS
SELECT flight_id,timestamp,x,y,path_id,path_variant,path_distance
FROM curated.aircraft_tracking;

-- Every active rule must have its observed parameter. Missing data is UNKNOWN.
CREATE OR REPLACE VIEW mart.v_weather_history AS
SELECT w.airport_id,w.timestamp,w.temperature_c,w.wind_speed_kmh,w.wind_direction_deg,
       w.visibility_km,w.precipitation_mm,w.humidity_pct,w.weather_condition,
  CASE WHEN bool_or(rule.rule_id IS NOT NULL AND rule.observed_value IS NULL) THEN 'UNKNOWN'
       WHEN bool_or(rule.triggered AND rule.severity='CRITICAL') THEN 'CRITICAL'
       WHEN bool_or(rule.triggered AND rule.severity='WARNING') THEN 'WARNING'
       ELSE 'NORMAL' END AS risk_level,
  COALESCE(jsonb_agg(jsonb_build_object('rule_id',rule.rule_id,'parameter',rule.weather_parameter,
    'observed_value',rule.observed_value,'threshold',rule.threshold,'severity',rule.severity,
    'direction',rule.direction) ORDER BY rule.rule_id)
    FILTER (WHERE rule.triggered),'[]'::jsonb) AS triggered_rules
FROM curated.weather_observations w
LEFT JOIN LATERAL (
  SELECT r.*,
    CASE r.weather_parameter
      WHEN 'temperature_c' THEN w.temperature_c
      WHEN 'wind_speed_kmh' THEN w.wind_speed_kmh
      WHEN 'wind_direction_deg' THEN w.wind_direction_deg
      WHEN 'visibility_km' THEN w.visibility_km
      WHEN 'precipitation_mm' THEN w.precipitation_mm
      WHEN 'humidity_pct' THEN w.humidity_pct END AS observed_value,
    CASE r.operator
      WHEN 'LT' THEN (CASE r.weather_parameter WHEN 'temperature_c' THEN w.temperature_c WHEN 'wind_speed_kmh' THEN w.wind_speed_kmh WHEN 'wind_direction_deg' THEN w.wind_direction_deg WHEN 'visibility_km' THEN w.visibility_km WHEN 'precipitation_mm' THEN w.precipitation_mm WHEN 'humidity_pct' THEN w.humidity_pct END) < r.threshold
      WHEN 'LTE' THEN (CASE r.weather_parameter WHEN 'temperature_c' THEN w.temperature_c WHEN 'wind_speed_kmh' THEN w.wind_speed_kmh WHEN 'wind_direction_deg' THEN w.wind_direction_deg WHEN 'visibility_km' THEN w.visibility_km WHEN 'precipitation_mm' THEN w.precipitation_mm WHEN 'humidity_pct' THEN w.humidity_pct END) <= r.threshold
      WHEN 'GT' THEN (CASE r.weather_parameter WHEN 'temperature_c' THEN w.temperature_c WHEN 'wind_speed_kmh' THEN w.wind_speed_kmh WHEN 'wind_direction_deg' THEN w.wind_direction_deg WHEN 'visibility_km' THEN w.visibility_km WHEN 'precipitation_mm' THEN w.precipitation_mm WHEN 'humidity_pct' THEN w.humidity_pct END) > r.threshold
      WHEN 'GTE' THEN (CASE r.weather_parameter WHEN 'temperature_c' THEN w.temperature_c WHEN 'wind_speed_kmh' THEN w.wind_speed_kmh WHEN 'wind_direction_deg' THEN w.wind_direction_deg WHEN 'visibility_km' THEN w.visibility_km WHEN 'precipitation_mm' THEN w.precipitation_mm WHEN 'humidity_pct' THEN w.humidity_pct END) >= r.threshold END AS triggered
  FROM operational.weather_rules r WHERE r.is_active
) rule ON true
GROUP BY w.airport_id,w.timestamp;

CREATE OR REPLACE VIEW mart.v_weather_current AS
SELECT airport.airport_id,history.timestamp,history.temperature_c,history.wind_speed_kmh,
  history.wind_direction_deg,history.visibility_km,history.precipitation_mm,
  history.humidity_pct,history.weather_condition,
  CASE WHEN history.timestamp IS NULL OR history.timestamp < now() - age.max_minutes * interval '1 minute'
       THEN 'UNKNOWN' ELSE history.risk_level END AS risk_level,
  CASE WHEN history.timestamp IS NULL OR history.timestamp < now() - age.max_minutes * interval '1 minute' OR history.risk_level='UNKNOWN' THEN 'UNKNOWN'
       WHEN EXISTS (SELECT 1 FROM jsonb_array_elements(history.triggered_rules) rule
         WHERE rule->>'severity'='CRITICAL' AND rule->>'direction' IN ('ARRIVAL','BOTH')) THEN 'ON_HOLD'
       ELSE 'ALLOWED' END AS arrivals,
  CASE WHEN history.timestamp IS NULL OR history.timestamp < now() - age.max_minutes * interval '1 minute' OR history.risk_level='UNKNOWN' THEN 'UNKNOWN'
       WHEN EXISTS (SELECT 1 FROM jsonb_array_elements(history.triggered_rules) rule
         WHERE rule->>'severity'='CRITICAL' AND rule->>'direction' IN ('DEPARTURE','BOTH')) THEN 'ON_HOLD'
       ELSE 'ALLOWED' END AS departures,
  COALESCE(history.triggered_rules,'[]'::jsonb) AS triggered_rules
FROM operational.airport airport
CROSS JOIN LATERAL (SELECT greatest(1,coalesce(nullif(current_setting('aeroflow.weather_max_age_minutes',true),'')::integer,60)) AS max_minutes) age
LEFT JOIN LATERAL (SELECT * FROM mart.v_weather_history h WHERE h.airport_id=airport.airport_id
  ORDER BY h.timestamp DESC LIMIT 1) history ON true;

CREATE OR REPLACE VIEW mart.v_flights AS
SELECT d.flight_id,d.flight->>'flight_number' AS flight_number,d.airline->>'name' AS airline_name,
  d.flight->>'direction' AS direction,d.flight->>'origin_airport' AS origin_airport,
  d.flight->>'destination_airport' AS destination_airport,
  CASE WHEN d.flight->>'direction'='ARRIVAL' THEN (d.flight->>'scheduled_arrival')::timestamptz
       ELSE (d.flight->>'scheduled_departure')::timestamptz END AS scheduled_time,
  d.estimated_time,COALESCE(d.actual_arrival,d.actual_departure) AS actual_time,
  d.status AS flight_status,d.delay_status,d.delay_minutes,d.flight->>'gate_id' AS gate_id,
  d.aircraft->>'airline_id' AS airline_id
FROM mart.v_flight_details d;

CREATE OR REPLACE VIEW mart.v_airport_overview AS
SELECT a.airport_id,(now() AT TIME ZONE a.timezone)::date AS date,
  (SELECT max(timestamp) FROM mart.v_radar_aircraft) AS updated_at,
  (SELECT count(DISTINCT aircraft_id) FROM mart.v_radar_aircraft WHERE on_ground) AS aircraft_at_airport,
  (SELECT count(DISTINCT aircraft_id) FROM mart.v_radar_aircraft) AS aircraft_in_radar,
  (SELECT count(DISTINCT aircraft_id) FROM mart.v_radar_aircraft WHERE NOT on_ground) AS airborne_aircraft,
  (SELECT count(*) FROM mart.v_flights f WHERE f.direction='ARRIVAL' AND (f.scheduled_time AT TIME ZONE a.timezone)::date=(now() AT TIME ZONE a.timezone)::date) AS daily_arrivals,
  (SELECT count(*) FROM mart.v_flights f WHERE f.direction='DEPARTURE' AND (f.scheduled_time AT TIME ZONE a.timezone)::date=(now() AT TIME ZONE a.timezone)::date) AS daily_departures,
  (SELECT count(*) FROM mart.v_flights f WHERE f.delay_status='DELAYED' AND f.flight_status<>'CANCELLED'
    AND (f.scheduled_time AT TIME ZONE a.timezone)::date=(now() AT TIME ZONE a.timezone)::date) AS delayed_flights,
  (SELECT count(*) FROM mart.v_flights f WHERE f.flight_status='CANCELLED'
    AND (f.scheduled_time AT TIME ZONE a.timezone)::date=(now() AT TIME ZONE a.timezone)::date) AS cancelled_flights,
  (SELECT count(*) FROM mart.v_gate_state WHERE status='AVAILABLE') AS available_gates,
  (SELECT count(*) FROM mart.v_gate_state WHERE status='OCCUPIED') AS occupied_gates,
  (SELECT count(*) FROM mart.v_gate_state WHERE status='CONFLICT') AS gate_conflicts
FROM operational.airport a;

-- Statistics views expose the minimum fact grain needed for inclusive API filters and exact recomputation.
CREATE OR REPLACE VIEW mart.v_flight_statistics AS
SELECT f.flight_id,f.date,f.airline_id,a.name AS airline_name,f.direction,f.scheduled_time,
       f.actual_time,f.status,f.delay_minutes,f.reason
FROM analytics.fact_flight f JOIN analytics.dim_airline a USING (airline_id);
CREATE OR REPLACE VIEW mart.v_gate_statistics AS
SELECT gate_id,aircraft_id,airline_id,occupied_at,released_at
FROM analytics.fact_gate_usage;
CREATE OR REPLACE VIEW mart.v_pipeline_runs AS SELECT * FROM monitoring.pipeline_runs;

GRANT USAGE ON SCHEMA operational,staging,curated,analytics,monitoring TO aeroflow_loader;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA operational,staging,curated,analytics,monitoring TO aeroflow_loader;
GRANT USAGE ON SCHEMA mart TO aeroflow_api;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO aeroflow_api;
