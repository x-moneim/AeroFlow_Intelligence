from datetime import date

from psycopg import Connection
from psycopg.rows import DictRow

from config import AIRPORT_TIMEZONE, WEATHER_MAX_AGE_MINUTES


def current(connection: Connection[DictRow]) -> DictRow | None:
    connection.execute("SELECT set_config('aeroflow.weather_max_age_minutes', %s, true)",
                       (str(WEATHER_MAX_AGE_MINUTES),))
    return connection.execute("""
        SELECT airport_id, timestamp, temperature_c, wind_speed_kmh, wind_direction_deg,
               visibility_km, precipitation_mm, humidity_pct, weather_condition,
               risk_level, arrivals, departures, triggered_rules,
               timestamp BETWEEN now() - %(max_age)s * interval '1 minute' AND now() AS fresh
        FROM mart.v_weather_current
    """, {"max_age": WEATHER_MAX_AGE_MINUTES}).fetchone()


def exposed_flights(connection: Connection[DictRow], directions: list[str]) -> list[DictRow]:
    return connection.execute("""
        SELECT flight_id, flight_number, direction
        FROM mart.v_flights
        WHERE direction = ANY(%s)
          AND flight_status IN ('SCHEDULED', 'IN_PROGRESS')
          AND COALESCE(estimated_time, scheduled_time) <= now() + interval '60 minutes'
          AND (flight_status = 'IN_PROGRESS' OR COALESCE(estimated_time, scheduled_time) >= now())
        ORDER BY COALESCE(estimated_time, scheduled_time), flight_id
    """, (directions,)).fetchall()


def history(connection: Connection[DictRow], start: date | None, end: date | None) -> list[DictRow]:
    return connection.execute("""
        SELECT airport_id, timestamp, temperature_c, wind_speed_kmh, wind_direction_deg,
               visibility_km, precipitation_mm, humidity_pct, weather_condition, risk_level
        FROM mart.v_weather_history
        WHERE (%(start)s::date IS NULL OR timestamp >= %(start)s::date::timestamp AT TIME ZONE %(timezone)s)
          AND (%(end)s::date IS NULL OR timestamp < (%(end)s::date + 1)::timestamp AT TIME ZONE %(timezone)s)
          AND (NOT %(recent)s OR timestamp BETWEEN now() - interval '24 hours' AND now())
        ORDER BY timestamp, airport_id
    """, {"start": start, "end": end, "timezone": AIRPORT_TIMEZONE,
          "recent": start is None and end is None}).fetchall()
