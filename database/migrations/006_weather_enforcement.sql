\set ON_ERROR_STOP on

BEGIN;
SELECT pg_advisory_xact_lock(173932001, 6);

CREATE TABLE IF NOT EXISTS operational.weather_enforcement (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    enabled boolean NOT NULL
);

\set initial_enforcement true
\getenv initial_enforcement SIM_ENFORCE_WEATHER
INSERT INTO operational.weather_enforcement (enabled)
VALUES (:'initial_enforcement'::boolean)
ON CONFLICT (singleton) DO NOTHING;

GRANT USAGE ON SCHEMA operational TO aeroflow_api;
GRANT SELECT (enabled), UPDATE (enabled) ON operational.weather_enforcement TO aeroflow_api;
COMMIT;
