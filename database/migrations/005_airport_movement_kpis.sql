\set ON_ERROR_STOP on

BEGIN;
SELECT pg_advisory_xact_lock(173932001, 5);

CREATE OR REPLACE VIEW mart.v_airport_overview AS
SELECT a.airport_id,day.local_date AS date,
  radar.updated_at,radar.aircraft_at_airport,radar.aircraft_in_radar,radar.airborne_aircraft,
  flights.daily_arrivals,flights.daily_departures,flights.delayed_flights,flights.cancelled_flights,
  gates.available_gates,gates.occupied_gates,gates.gate_conflicts,
  flights.daily_actual_arrivals,flights.daily_actual_departures
FROM operational.airport a
CROSS JOIN LATERAL (VALUES ((now() AT TIME ZONE a.timezone)::date)) day(local_date)
CROSS JOIN (
  SELECT max(timestamp) AS updated_at,
         count(*) FILTER (WHERE on_ground) AS aircraft_at_airport,
         count(*) AS aircraft_in_radar,
         count(*) FILTER (WHERE NOT on_ground) AS airborne_aircraft
  FROM mart.v_radar_aircraft
) radar
CROSS JOIN (
  SELECT count(*) FILTER (WHERE status='AVAILABLE') AS available_gates,
         count(*) FILTER (WHERE status='OCCUPIED') AS occupied_gates,
         count(*) FILTER (WHERE status='CONFLICT') AS gate_conflicts
  FROM mart.v_gate_state
) gates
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

-- The airport and gates are static after seeding and may never be auto-analyzed.
ANALYZE operational.airport, operational.gates;

COMMIT;
