from psycopg import Connection
from psycopg.rows import DictRow


def layout(connection: Connection[DictRow]) -> DictRow | None:
    return connection.execute("""
        SELECT l.layout, p.paths
        FROM mart.v_airport_layout l
        JOIN mart.v_airport_paths p USING (airport_id)
    """).fetchone()


def radar_metadata(connection: Connection[DictRow]) -> DictRow | None:
    return connection.execute("""
        SELECT simulation_id, last_sequence, updated_at
        FROM mart.v_radar_snapshot_metadata
    """).fetchone()


def radar_aircraft(connection: Connection[DictRow]) -> list[DictRow]:
    return connection.execute("""
        SELECT aircraft_id, flight_id, x, y, heading_deg, altitude_m,
               speed_kmh, flight_phase, on_ground, path_id, path_variant, path_distance,
               gate_id, timestamp
        FROM mart.v_radar_aircraft
        ORDER BY aircraft_id
    """).fetchall()


def gates(connection: Connection[DictRow]) -> list[DictRow]:
    return connection.execute("""
        SELECT gate_id, status, aircraft_id, flight_id, reserved_at, occupied_at
        FROM mart.v_gate_state
        ORDER BY gate_id
    """).fetchall()


def overview(connection: Connection[DictRow]) -> DictRow | None:
    return connection.execute("""
        SELECT airport_id, date, COALESCE(updated_at, now()) AS updated_at, aircraft_at_airport,
               aircraft_in_radar, airborne_aircraft, daily_arrivals, daily_departures,
               daily_actual_arrivals, daily_actual_departures,
               delayed_flights, cancelled_flights, available_gates, occupied_gates, gate_conflicts
        FROM mart.v_airport_overview
    """).fetchone()
