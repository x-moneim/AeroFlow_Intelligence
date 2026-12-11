from datetime import date, datetime

from psycopg import Connection
from psycopg.rows import DictRow

from config import AIRPORT_TIMEZONE
from models import Direction, FlightStatus


def details(connection: Connection[DictRow], flight_id: str) -> DictRow | None:
    return connection.execute("""
        SELECT aircraft, airline, flight, tracking, status, delay_status, delay_minutes,
               estimated_time, actual_arrival, actual_departure
        FROM mart.v_flight_details
        WHERE flight_id = %s
    """, (flight_id,)).fetchone()


def track(
    connection: Connection[DictRow], flight_id: str, start: datetime | None, end: datetime | None,
    radar_zone: dict,
) -> list[DictRow]:
    return connection.execute("""
        SELECT timestamp, x, y
        FROM mart.v_flight_track
        WHERE flight_id = %(flight_id)s
          AND (%(start)s::timestamptz IS NULL OR timestamp >= %(start)s)
          AND (%(end)s::timestamptz IS NULL OR timestamp <= %(end)s)
          AND ((x - %(cx)s) / %(rx)s)^2 + ((y - %(cy)s) / %(ry)s)^2 <= 1.0001
        ORDER BY timestamp, x, y
    """, {"flight_id": flight_id, "start": start, "end": end, **radar_zone}).fetchall()


def list_flights(
    connection: Connection[DictRow], local_date: date | None, direction: Direction | None,
    status: FlightStatus | None, airline_id: str | None,
) -> list[DictRow]:
    return connection.execute("""
        SELECT flight_id, flight_number, airline_name, direction, origin_airport, destination_airport,
               scheduled_time, estimated_time, actual_time, flight_status, delay_status, delay_minutes, gate_id
        FROM mart.v_flights
        WHERE (%(date)s::date IS NULL OR (scheduled_time AT TIME ZONE %(timezone)s)::date = %(date)s)
          AND (%(direction)s::text IS NULL OR direction = %(direction)s)
          AND (%(status)s::text IS NULL OR flight_status = %(status)s)
          AND (%(airline_id)s::text IS NULL OR airline_id = %(airline_id)s)
        ORDER BY scheduled_time, flight_id
    """, {"date": local_date, "timezone": AIRPORT_TIMEZONE, "direction": direction,
          "status": status, "airline_id": airline_id}).fetchall()
