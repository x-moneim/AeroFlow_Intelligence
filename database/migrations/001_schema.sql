\set ON_ERROR_STOP on
\getenv loader_password AEROFLOW_LOADER_PASSWORD
\getenv api_password AEROFLOW_API_PASSWORD
\getenv airflow_password AEROFLOW_AIRFLOW_PASSWORD
SELECT format('CREATE ROLE aeroflow_loader LOGIN PASSWORD %L', :'loader_password') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='aeroflow_loader') \gexec
SELECT format('CREATE ROLE aeroflow_api LOGIN PASSWORD %L', :'api_password') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='aeroflow_api') \gexec
SELECT format('CREATE ROLE aeroflow_airflow LOGIN PASSWORD %L', :'airflow_password') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='aeroflow_airflow') \gexec
SELECT 'CREATE DATABASE aeroflow_airflow OWNER aeroflow_airflow' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='aeroflow_airflow') \gexec
REVOKE ALL ON DATABASE aeroflow FROM PUBLIC;
GRANT CONNECT ON DATABASE aeroflow TO aeroflow_loader, aeroflow_api;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA IF NOT EXISTS operational;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS curated;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS monitoring;

CREATE TABLE operational.airport (
  airport_id text PRIMARY KEY,
  layout jsonb NOT NULL CHECK (jsonb_typeof(layout)='object' AND layout->>'airport_id'=airport_id),
  timezone text NOT NULL,
  weather_latitude numeric(9,6) NOT NULL CHECK (weather_latitude BETWEEN -90 AND 90),
  weather_longitude numeric(9,6) NOT NULL CHECK (weather_longitude BETWEEN -180 AND 180)
);
CREATE TABLE operational.gates (
  gate_id text PRIMARY KEY,
  airport_id text NOT NULL REFERENCES operational.airport(airport_id),
  definition jsonb NOT NULL CHECK (jsonb_typeof(definition)='object' AND definition->>'gate_id'=gate_id)
);
CREATE TABLE operational.paths (
  path_id text NOT NULL,
  variant text NOT NULL CHECK (variant IN ('forward','arrival','departure')),
  definition jsonb NOT NULL CHECK (jsonb_typeof(definition)='object' AND definition->>'path_id'=path_id AND definition->>'variant'=variant),
  PRIMARY KEY (path_id,variant)
);
CREATE TABLE operational.airlines (
  airline_id text PRIMARY KEY,
  name text NOT NULL,
  code text NOT NULL UNIQUE,
  country text NOT NULL
);
CREATE TABLE operational.weather_rules (
  rule_id text PRIMARY KEY,
  weather_parameter text NOT NULL CHECK (weather_parameter IN ('temperature_c','wind_speed_kmh','wind_direction_deg','visibility_km','precipitation_mm','humidity_pct')),
  operator text NOT NULL CHECK (operator IN ('LT','LTE','GT','GTE')),
  threshold double precision NOT NULL,
  severity text NOT NULL CHECK (severity IN ('WARNING','CRITICAL')),
  direction text NOT NULL CHECK (direction IN ('ARRIVAL','DEPARTURE','BOTH')),
  is_active boolean NOT NULL
);
CREATE TABLE operational.aircraft (
  aircraft_id text PRIMARY KEY,
  airline_id text NOT NULL REFERENCES operational.airlines(airline_id),
  registration text NOT NULL UNIQUE,
  model text NOT NULL,
  passenger_capacity integer NOT NULL CHECK (passenger_capacity >= 0)
);
CREATE TABLE operational.flights (
  flight_id text PRIMARY KEY,
  aircraft_id text NOT NULL REFERENCES operational.aircraft(aircraft_id),
  flight_number text NOT NULL,
  direction text NOT NULL CHECK (direction IN ('ARRIVAL','DEPARTURE')),
  origin_airport text NOT NULL,
  destination_airport text NOT NULL,
  scheduled_departure timestamptz NOT NULL,
  scheduled_arrival timestamptz NOT NULL,
  gate_id text REFERENCES operational.gates(gate_id),
  passenger_count integer NOT NULL CHECK (passenger_count >= 0),
  CHECK (scheduled_departure <= scheduled_arrival)
);
CREATE INDEX flights_aircraft_time_idx ON operational.flights (aircraft_id, scheduled_departure);
CREATE INDEX flights_local_arrival_idx ON operational.flights (scheduled_arrival) WHERE direction='ARRIVAL';
CREATE INDEX flights_local_departure_idx ON operational.flights (scheduled_departure) WHERE direction='DEPARTURE';

CREATE FUNCTION operational.check_flight_capacity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.passenger_count > (SELECT passenger_capacity FROM operational.aircraft WHERE aircraft_id=NEW.aircraft_id) THEN
    RAISE EXCEPTION 'passenger_count exceeds aircraft capacity';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER check_flight_capacity BEFORE INSERT OR UPDATE OF passenger_count,aircraft_id ON operational.flights
  FOR EACH ROW EXECUTE FUNCTION operational.check_flight_capacity();

CREATE TABLE staging.events (
  schema_version text NOT NULL CHECK (schema_version='1.0'),
  simulation_id uuid NOT NULL,
  event_id uuid PRIMARY KEY,
  sequence bigint NOT NULL CHECK (sequence >= 1),
  event_type text NOT NULL CHECK (event_type IN ('AIRCRAFT_CREATED','FLIGHT_CREATED','AIRCRAFT_POSITION_UPDATED','FLIGHT_EVENT')),
  timestamp timestamptz NOT NULL,
  data jsonb NOT NULL CHECK (jsonb_typeof(data)='object'),
  UNIQUE (simulation_id,sequence)
);
CREATE INDEX events_run_time_idx ON staging.events (simulation_id,timestamp DESC,sequence DESC);
CREATE TABLE staging.weather (
  airport_id text NOT NULL REFERENCES operational.airport(airport_id),
  timestamp timestamptz NOT NULL,
  temperature_c double precision,
  wind_speed_kmh double precision CHECK (wind_speed_kmh >= 0),
  wind_direction_deg double precision CHECK (wind_direction_deg >= 0 AND wind_direction_deg < 360),
  visibility_km double precision CHECK (visibility_km >= 0),
  precipitation_mm double precision CHECK (precipitation_mm >= 0),
  humidity_pct double precision CHECK (humidity_pct BETWEEN 0 AND 100),
  weather_condition text,
  PRIMARY KEY (airport_id,timestamp)
);

CREATE TABLE curated.aircraft_tracking (
  event_id uuid PRIMARY KEY REFERENCES staging.events(event_id),
  simulation_id uuid NOT NULL,
  sequence bigint NOT NULL CHECK (sequence >= 1),
  timestamp timestamptz NOT NULL,
  aircraft_id text NOT NULL REFERENCES operational.aircraft(aircraft_id),
  flight_id text NOT NULL REFERENCES operational.flights(flight_id),
  x double precision NOT NULL CHECK (x BETWEEN 0 AND 6000),
  y double precision NOT NULL CHECK (y BETWEEN 0 AND 3600),
  heading_deg double precision NOT NULL CHECK (heading_deg >= 0 AND heading_deg < 360),
  altitude_m double precision NOT NULL CHECK (altitude_m >= 0),
  speed_kmh double precision NOT NULL CHECK (speed_kmh >= 0),
  flight_phase text NOT NULL CHECK (flight_phase IN ('APPROACH','LANDED','TAXI_TO_GATE','AT_GATE','BOARDING','TAXI_TO_RUNWAY','TAKEOFF','DEPARTING','EXITED')),
  on_ground boolean NOT NULL,
  path_id text,
  path_variant text,
  path_distance double precision CHECK (path_distance >= 0),
  gate_id text REFERENCES operational.gates(gate_id),
  FOREIGN KEY (path_id,path_variant) REFERENCES operational.paths(path_id,variant),
  CHECK ((path_id IS NULL) = (path_variant IS NULL)),
  CHECK (path_id IS NOT NULL OR path_distance IS NULL)
);
CREATE INDEX tracking_latest_idx ON curated.aircraft_tracking (simulation_id,aircraft_id,timestamp DESC,sequence DESC);
CREATE INDEX tracking_flight_time_idx ON curated.aircraft_tracking (flight_id,timestamp);
CREATE TABLE curated.flight_events (
  event_id uuid PRIMARY KEY REFERENCES staging.events(event_id),
  simulation_id uuid NOT NULL,
  sequence bigint NOT NULL CHECK (sequence >= 1),
  timestamp timestamptz NOT NULL,
  aircraft_id text NOT NULL REFERENCES operational.aircraft(aircraft_id),
  flight_id text NOT NULL REFERENCES operational.flights(flight_id),
  event_type text NOT NULL CHECK (event_type IN ('RADAR_ENTERED','LANDED','GATE_RESERVED','GATE_OCCUPIED','BOARDING_STARTED','GATE_RELEASED','TAKEOFF','RADAR_EXITED','FLIGHT_ESTIMATE_UPDATED','FLIGHT_DELAYED','FLIGHT_CANCELLED')),
  gate_id text REFERENCES operational.gates(gate_id),
  reason text CHECK (reason IN ('WEATHER','TECHNICAL','GATE_CONFLICT','OTHER','UNKNOWN')),
  estimated_time timestamptz
);
CREATE INDEX flight_events_flight_time_idx ON curated.flight_events (flight_id,timestamp,sequence);
CREATE INDEX flight_events_gate_time_idx ON curated.flight_events (gate_id,timestamp,sequence);
CREATE TABLE curated.weather_observations (
  airport_id text NOT NULL REFERENCES operational.airport(airport_id),
  timestamp timestamptz NOT NULL,
  temperature_c double precision,
  wind_speed_kmh double precision CHECK (wind_speed_kmh >= 0),
  wind_direction_deg double precision CHECK (wind_direction_deg >= 0 AND wind_direction_deg < 360),
  visibility_km double precision CHECK (visibility_km >= 0),
  precipitation_mm double precision CHECK (precipitation_mm >= 0),
  humidity_pct double precision CHECK (humidity_pct BETWEEN 0 AND 100),
  weather_condition text,
  PRIMARY KEY (airport_id,timestamp)
);
CREATE INDEX weather_latest_idx ON curated.weather_observations (airport_id,timestamp DESC);

CREATE FUNCTION curated.check_event_entity() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  owner_aircraft text;
  route_length double precision;
  expected_type text;
  stored staging.events%ROWTYPE;
BEGIN
  SELECT aircraft_id INTO owner_aircraft FROM operational.flights WHERE flight_id=NEW.flight_id;
  IF owner_aircraft IS DISTINCT FROM NEW.aircraft_id THEN
    RAISE EXCEPTION 'flight does not belong to aircraft';
  END IF;
  expected_type := CASE TG_TABLE_NAME WHEN 'aircraft_tracking' THEN 'AIRCRAFT_POSITION_UPDATED' ELSE 'FLIGHT_EVENT' END;
  SELECT * INTO stored FROM staging.events WHERE event_id=NEW.event_id;
  IF stored.event_type IS DISTINCT FROM expected_type OR stored.simulation_id IS DISTINCT FROM NEW.simulation_id
     OR stored.sequence IS DISTINCT FROM NEW.sequence OR stored.timestamp IS DISTINCT FROM NEW.timestamp THEN
    RAISE EXCEPTION 'curated event metadata differs from staging event';
  END IF;
  IF TG_TABLE_NAME='aircraft_tracking' AND (to_jsonb(NEW)->>'path_distance') IS NOT NULL THEN
    SELECT (definition->>'length')::double precision INTO route_length FROM operational.paths
      WHERE path_id=NEW.path_id AND variant=NEW.path_variant;
    IF route_length IS NULL OR (to_jsonb(NEW)->>'path_distance')::double precision > route_length THEN
      RAISE EXCEPTION 'path_distance exceeds selected path geometry';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER check_tracking BEFORE INSERT OR UPDATE ON curated.aircraft_tracking
  FOR EACH ROW EXECUTE FUNCTION curated.check_event_entity();
CREATE TRIGGER check_flight_event BEFORE INSERT OR UPDATE ON curated.flight_events
  FOR EACH ROW EXECUTE FUNCTION curated.check_event_entity();

CREATE TABLE analytics.dim_date (date date PRIMARY KEY);
CREATE TABLE analytics.dim_airline (
  airline_id text PRIMARY KEY REFERENCES operational.airlines(airline_id),
  name text NOT NULL,
  code text NOT NULL
);
CREATE TABLE analytics.dim_gate (
  gate_id text PRIMARY KEY REFERENCES operational.gates(gate_id)
);
CREATE TABLE analytics.fact_flight (
  flight_id text PRIMARY KEY REFERENCES operational.flights(flight_id),
  date date NOT NULL REFERENCES analytics.dim_date(date),
  airline_id text NOT NULL REFERENCES analytics.dim_airline(airline_id),
  direction text NOT NULL CHECK (direction IN ('ARRIVAL','DEPARTURE')),
  scheduled_time timestamptz NOT NULL,
  actual_time timestamptz,
  status text NOT NULL CHECK (status IN ('SCHEDULED','IN_PROGRESS','COMPLETED','CANCELLED')),
  delay_minutes double precision,
  reason text CHECK (reason IN ('WEATHER','TECHNICAL','GATE_CONFLICT','OTHER','UNKNOWN'))
);
CREATE INDEX fact_flight_date_idx ON analytics.fact_flight (date,airline_id,direction);
CREATE TABLE analytics.fact_gate_usage (
  gate_id text NOT NULL REFERENCES analytics.dim_gate(gate_id),
  aircraft_id text NOT NULL REFERENCES operational.aircraft(aircraft_id),
  occupied_at timestamptz NOT NULL,
  airline_id text NOT NULL REFERENCES analytics.dim_airline(airline_id),
  released_at timestamptz CHECK (released_at IS NULL OR released_at >= occupied_at),
  PRIMARY KEY (gate_id,aircraft_id,occupied_at)
);
CREATE INDEX fact_gate_usage_time_idx ON analytics.fact_gate_usage (occupied_at,released_at);
CREATE TABLE monitoring.pipeline_runs (
  run_id uuid PRIMARY KEY,
  pipeline_name text NOT NULL,
  interval_start timestamptz NOT NULL,
  interval_end timestamptz NOT NULL,
  started_at timestamptz NOT NULL,
  finished_at timestamptz,
  status text NOT NULL CHECK (status IN ('RUNNING','SUCCEEDED','FAILED')),
  processed_count bigint NOT NULL CHECK (processed_count >= 0),
  rejected_count bigint NOT NULL CHECK (rejected_count >= 0),
  duplicate_count bigint NOT NULL CHECK (duplicate_count >= 0),
  latest_event_at timestamptz,
  error_message text,
  CHECK (interval_end >= interval_start),
  CHECK (finished_at IS NULL OR finished_at >= started_at)
);
