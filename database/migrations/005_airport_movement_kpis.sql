\set ON_ERROR_STOP on

BEGIN;
SELECT pg_advisory_xact_lock(173932001, 5);

CREATE OR REPLACE VIEW mart.v_airport_overview AS
SELECT a.airport_id,day.local_date AS date,
  (SELECT max(timestamp) FROM mart.v_radar_aircraft) AS updated_at,
  (SELECT count(DISTINCT aircraft_id) FROM mart.v_radar_aircraft WHERE on_ground) AS aircraft_at_airport,
  (SELECT count(DISTINCT aircraft_id) FROM mart.v_radar_aircraft) AS aircraft_in_radar,
  (SELECT count(DISTINCT aircraft_id) FROM mart.v_radar_aircraft WHERE NOT on_ground) AS airborne_aircraft,
  flights.daily_arrivals,flights.daily_departures,flights.delayed_flights,flights.cancelled_flights,
  (SELECT count(*) FROM mart.v_gate_state WHERE status='AVAILABLE') AS available_gates,
  (SELECT count(*) FROM mart.v_gate_state WHERE status='OCCUPIED') AS occupied_gates,
  (SELECT count(*) FROM mart.v_gate_state WHERE status='CONFLICT') AS gate_conflicts,
  flights.daily_actual_arrivals,flights.daily_actual_departures
FROM operational.airport a
CROSS JOIN LATERAL (VALUES ((now() AT TIME ZONE a.timezone)::date)) day(local_date)
CROSS JOIN LATERAL (
  -- v_flights has one row per flight. Its actual time is the earliest accepted
  -- LANDED event for an arrival or TAKEOFF event for a departure.
  SELECT count(*) FILTER (WHERE scheduled_today AND direction='ARRIVAL') AS daily_arrivals,
         count(*) FILTER (WHERE scheduled_today AND direction='DEPARTURE') AS daily_departures,
         count(*) FILTER (WHERE scheduled_today AND delay_status='DELAYED' AND flight_status<>'CANCELLED') AS delayed_flights,
         count(*) FILTER (WHERE scheduled_today AND flight_status='CANCELLED') AS cancelled_flights,
         count(*) FILTER (WHERE moved_today AND direction='ARRIVAL' AND destination_airport=a.airport_id) AS daily_actual_arrivals,
         count(*) FILTER (WHERE moved_today AND direction='DEPARTURE' AND origin_airport=a.airport_id) AS daily_actual_departures
  FROM (
    SELECT direction,origin_airport,destination_airport,delay_status,flight_status,
           (scheduled_time AT TIME ZONE a.timezone)::date=day.local_date AS scheduled_today,
           (actual_time AT TIME ZONE a.timezone)::date=day.local_date AS moved_today
    FROM mart.v_flights
  ) f
) flights;

COMMIT;
