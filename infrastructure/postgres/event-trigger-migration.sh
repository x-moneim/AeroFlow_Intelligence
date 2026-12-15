#!/bin/sh
set -eu

server_ready() {
    # The image's temporary init server has no TCP listener.
    pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -t 1
}

sql() {
    psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"
}

case "${1:-}" in
    apply)
        attempts=0
        until server_ready; do
            attempts=$((attempts + 1))
            if [ "$attempts" -ge 90 ]; then
                printf 'PostgreSQL did not become ready for migrations.\n' >&2
                exit 1
            fi
            sleep 1
        done
        sql -f /docker-entrypoint-initdb.d/003_event_entity_trigger_guard.sql \
            -f /opt/aeroflow/004_radar_snapshot_watermark.sql \
            -f /opt/aeroflow/005_airport_movement_kpis.sql \
            -f /opt/aeroflow/006_weather_enforcement.sql \
            -f /opt/aeroflow/007_historical_flight_gate.sql
        ;;
    check)
        server_ready
        applied=$(sql -Atc "
            SELECT obj_description(to_regprocedure('curated.check_event_entity()'), 'pg_proc') = 'aeroflow:003_event_entity_trigger_guard'
                AND to_regclass('mart.v_radar_snapshot_metadata') IS NOT NULL
                AND (SELECT count(*) FROM pg_attribute
                     WHERE attrelid = to_regclass('mart.v_airport_overview')
                       AND attname IN ('daily_actual_arrivals', 'daily_actual_departures')
                       AND NOT attisdropped) = 2
                AND to_regclass('operational.weather_enforcement') IS NOT NULL")
        [ "$applied" = "t" ]
        # Running containers may see this script before Compose mounts migration 007.
        if [ -f /opt/aeroflow/007_historical_flight_gate.sql ]; then
            applied=$(sql -Atc "SELECT obj_description(to_regclass('mart.v_flight_details'), 'pg_class')
                = 'aeroflow:007_historical_flight_gate'")
            [ "$applied" = "t" ]
        fi
        ;;
    *)
        printf 'Expected apply or check.\n' >&2
        exit 2
        ;;
esac
