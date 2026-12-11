from datetime import date, datetime

from psycopg import Connection
from psycopg.rows import DictRow

from config import AIRPORT_TIMEZONE, STATISTICS_PIPELINE_NAME

# Read the published fact grain and classify it for the requested aggregates.
SELECTED_FLIGHTS = """
    SELECT date, airline_id, airline_name, direction, actual_time, status, delay_minutes, reason,
           status = 'COMPLETED' AND actual_time IS NOT NULL AND delay_minutes >= 15 AS delayed,
           status = 'COMPLETED' AND actual_time IS NOT NULL AND delay_minutes < 15 AS on_time
    FROM mart.v_flight_statistics
    WHERE (%(start)s::date IS NULL OR date >= %(start)s)
      AND (%(end)s::date IS NULL OR date <= %(end)s)
      AND (%(airline_id)s::text IS NULL OR airline_id = %(airline_id)s)
      AND (NOT %(recent)s OR scheduled_time BETWEEN now() - interval '24 hours' AND now())
"""


def publication(connection: Connection[DictRow]) -> DictRow | None:
    return connection.execute("""
        SELECT finished_at AS updated_at, LEAST(interval_end, now()) AS data_through
        FROM mart.v_pipeline_runs
        WHERE pipeline_name = %s AND status = 'SUCCEEDED' AND finished_at IS NOT NULL
        ORDER BY interval_end DESC, finished_at DESC
        LIMIT 1
    """, (STATISTICS_PIPELINE_NAME,)).fetchone()


def flight_counts(connection: Connection[DictRow], filters: dict) -> list[DictRow]:
    return connection.execute(f"""
        WITH flights AS ({SELECTED_FLIGHTS})
        SELECT airline_id, max(airline_name) AS airline_name, count(*) AS total_flights,
               count(*) FILTER (WHERE status = 'COMPLETED') AS completed_flights,
               count(*) FILTER (WHERE delayed) AS delayed_flights,
               count(*) FILTER (WHERE on_time) AS on_time_flights,
               count(*) FILTER (WHERE status = 'CANCELLED') AS cancelled_flights,
               avg(delay_minutes) FILTER (WHERE delayed) AS average_delay_min
        FROM flights
        GROUP BY GROUPING SETS ((), (airline_id))
        ORDER BY GROUPING(airline_id) DESC, airline_id
    """, filters).fetchall()


def traffic(connection: Connection[DictRow], filters: dict) -> list[DictRow]:
    return connection.execute(f"""
        WITH flights AS ({SELECTED_FLIGHTS}), movements AS (
            SELECT date, direction,
                   extract(hour FROM actual_time AT TIME ZONE %(timezone)s)::int AS hour
            FROM flights
        )
        SELECT date, hour, count(*) FILTER (WHERE direction = 'ARRIVAL') AS arrivals,
               count(*) FILTER (WHERE direction = 'DEPARTURE') AS departures
        FROM movements
        GROUP BY GROUPING SETS ((date), (hour))
        HAVING date IS NOT NULL OR hour IS NOT NULL
        ORDER BY date, hour
    """, {**filters, "timezone": AIRPORT_TIMEZONE}).fetchall()


def causes(connection: Connection[DictRow], filters: dict) -> list[DictRow]:
    return connection.execute(f"""
        WITH flights AS ({SELECTED_FLIGHTS})
        SELECT status, COALESCE(reason, 'UNKNOWN') AS reason, count(*) AS flight_count,
               sum(delay_minutes) FILTER (WHERE delayed) AS total_delay_min
        FROM flights
        WHERE delayed OR status = 'CANCELLED'
        GROUP BY status, COALESCE(reason, 'UNKNOWN')
        ORDER BY flight_count DESC, reason
    """, filters).fetchall()


def weather_impact(connection: Connection[DictRow], filters: dict) -> list[DictRow]:
    return connection.execute(f"""
        WITH flights AS ({SELECTED_FLIGHTS})
        SELECT date, count(*) FILTER (WHERE delayed) AS weather_delayed_flights,
               count(*) FILTER (WHERE status = 'CANCELLED') AS weather_cancelled_flights,
               avg(delay_minutes) FILTER (WHERE delayed) AS average_weather_delay_min
        FROM flights
        WHERE reason = 'WEATHER' AND (delayed OR status = 'CANCELLED')
        GROUP BY GROUPING SETS ((), (date))
        ORDER BY GROUPING(date) DESC, date
    """, filters).fetchall()


def gates(
    connection: Connection[DictRow], start: date, end: date, airline_id: str | None, data_through: datetime,
) -> list[DictRow]:
    return connection.execute("""
        WITH bounds AS (
            SELECT %(start)s::date::timestamp AT TIME ZONE %(timezone)s AS start_at,
                   LEAST((%(end)s::date + 1)::timestamp AT TIME ZONE %(timezone)s,
                         %(data_through)s) AS end_at
        ), clipped AS (
            SELECT gate_id, aircraft_id, occupied_at, released_at <= %(data_through)s AS completed,
                   GREATEST(occupied_at, start_at) AS occupied_from,
                   LEAST(COALESCE(released_at, end_at), end_at) AS occupied_until
            FROM mart.v_gate_statistics CROSS JOIN bounds
            WHERE occupied_at < end_at AND (released_at IS NULL OR released_at > start_at)
              AND (%(airline_id)s::text IS NULL OR airline_id = %(airline_id)s)
        ), intervals AS (
            SELECT gate_id, aircraft_id, occupied_at, completed,
                   tstzrange(occupied_from, occupied_until) AS occupied
            FROM clipped
            WHERE occupied_from < occupied_until
        ), usage AS (
            SELECT gate_id, count(*) AS total_assignments, range_agg(occupied) AS occupied_union,
                   avg(extract(epoch FROM upper(occupied) - lower(occupied)) / 60)
                       FILTER (WHERE completed) AS average_occupancy_min
            FROM intervals
            GROUP BY gate_id
        ), conflicts AS (
            SELECT a.gate_id, count(*) AS conflict_count
            FROM intervals a JOIN intervals b ON a.gate_id = b.gate_id AND a.occupied && b.occupied
                AND (a.aircraft_id, a.occupied_at) < (b.aircraft_id, b.occupied_at)
            GROUP BY a.gate_id
        )
        SELECT gate_id, COALESCE(total_assignments, 0) AS total_assignments,
               COALESCE((SELECT sum(extract(epoch FROM upper(span) - lower(span)) / 60)
                         FROM unnest(occupied_union) AS span), 0) AS occupied_minutes,
               GREATEST(extract(epoch FROM end_at - start_at) / 60, 0) AS available_minutes,
               average_occupancy_min, COALESCE(conflict_count, 0) AS conflict_count
        FROM mart.v_gate_state CROSS JOIN bounds
        LEFT JOIN usage USING (gate_id)
        LEFT JOIN conflicts USING (gate_id)
        ORDER BY gate_id
    """, {"start": start, "end": end, "timezone": AIRPORT_TIMEZONE, "airline_id": airline_id,
          "data_through": data_through}).fetchall()
