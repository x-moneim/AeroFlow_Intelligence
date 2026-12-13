
\set ON_ERROR_STOP on

-- Validate shared event metadata for aircraft_tracking and flight_events.
-- Read tracking-only fields through JSON to avoid accessing missing fields
-- on curated.flight_events.

BEGIN;
-- Serialize init, startup hook and manual invocation of this migration.
SELECT pg_advisory_xact_lock(173932001, 3);
SELECT obj_description(to_regprocedure('curated.check_event_entity()'), 'pg_proc')
    IS DISTINCT FROM 'aeroflow:003_event_entity_trigger_guard' AS apply_migration \gset
\if :apply_migration

CREATE OR REPLACE FUNCTION curated.check_event_entity()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    owner_aircraft text;
    route_length double precision;
    path_distance_value double precision;
    expected_type text;
    stored staging.events%ROWTYPE;
BEGIN
    -- Verify that the flight belongs to the aircraft.
    SELECT aircraft_id
    INTO owner_aircraft
    FROM operational.flights
    WHERE flight_id = NEW.flight_id;

    IF owner_aircraft IS DISTINCT FROM NEW.aircraft_id THEN
        RAISE EXCEPTION 'flight does not belong to aircraft';
    END IF;

    -- Determine the expected source event type.
    expected_type := CASE TG_TABLE_NAME
        WHEN 'aircraft_tracking' THEN 'AIRCRAFT_POSITION_UPDATED'
        ELSE 'FLIGHT_EVENT'
    END;

    -- Verify that the curated row matches its staging event.
    SELECT *
    INTO stored
    FROM staging.events
    WHERE event_id = NEW.event_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'staging event does not exist';
    END IF;

    IF stored.event_type IS DISTINCT FROM expected_type
       OR stored.simulation_id IS DISTINCT FROM NEW.simulation_id
       OR stored.sequence IS DISTINCT FROM NEW.sequence
       OR stored.timestamp IS DISTINCT FROM NEW.timestamp THEN
        RAISE EXCEPTION 'curated event metadata differs from staging event';
    END IF;

    -- Validate path distance only for aircraft tracking records.
    IF TG_TABLE_NAME = 'aircraft_tracking' THEN

        path_distance_value :=
            NULLIF(to_jsonb(NEW)->>'path_distance', '')::double precision;

        IF path_distance_value IS NOT NULL THEN

            SELECT (definition->>'length')::double precision
            INTO route_length
            FROM operational.paths
            WHERE path_id = NEW.path_id
              AND variant = NEW.path_variant;

            IF route_length IS NULL
               OR path_distance_value > route_length THEN
                RAISE EXCEPTION 'path_distance exceeds selected path geometry';
            END IF;

        END IF;
    END IF;

    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION curated.check_event_entity() IS 'aeroflow:003_event_entity_trigger_guard';
\endif
COMMIT;
