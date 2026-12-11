from datetime import date, datetime

from psycopg import Connection
from psycopg.rows import DictRow

from database import read_transaction
from errors import ApiError, DataUnavailable
from models import Direction, FlightDetailsResponse, FlightsResponse, FlightStatus, FlightTrackResponse, Point
from repositories import flights as repository
from services.airport import airport_geometry
from services.filters import validate_range


def flight_details(connection: Connection[DictRow], flight_id: str) -> FlightDetailsResponse:
    row = repository.details(connection, flight_id)
    if row is None:
        raise ApiError(404, "Flight not found")
    return FlightDetailsResponse.model_validate(row)


def details(flight_id: str) -> FlightDetailsResponse:
    with read_transaction() as connection:
        return flight_details(connection, flight_id)


def planned_route(layout: dict, paths: dict, gate_id: str | None, direction: Direction) -> list[Point]:
    if gate_id is None:
        return []

    try:
        route = next(route for route in layout["route_templates"] if route["gate_id"] == gate_id)
        waypoints = {(path["path_id"], path["variant"]): path["waypoints"] for path in paths["paths"]}
        result = []
        for segment in route[direction.lower()]:
            points = waypoints[segment["path_id"], segment["variant"]]
            first, last = segment["from_index"], segment["to_index"]
            if not 0 <= first <= last < len(points):
                raise DataUnavailable("Published route segment is out of bounds")
            for point in points[first:last + 1]:
                position = Point(x=point["x"], y=point["y"])
                if not result or result[-1] != position:
                    result.append(position)
        return result
    except (KeyError, StopIteration) as error:
        raise DataUnavailable("Published route geometry unavailable") from error


def track(flight_id: str, start: datetime | None, end: datetime | None) -> FlightTrackResponse:
    validate_range(start, end)
    with read_transaction() as connection:
        details = flight_details(connection, flight_id)
        geometry = airport_geometry(connection)
        actual = repository.track(connection, flight_id, start, end, geometry.layout["radar_zone"])

    gate_id = (details.tracking.gate_id if details.tracking else None) or details.flight.gate_id
    route = planned_route(geometry.layout, geometry.paths, gate_id, details.flight.direction)
    return FlightTrackResponse(flight_id=flight_id, planned_route=route, actual_track=actual)


def list_flights(
    local_date: date | None, direction: Direction | None, status: FlightStatus | None, airline_id: str | None,
) -> FlightsResponse:
    with read_transaction() as connection:
        rows = repository.list_flights(connection, local_date, direction, status, airline_id)
    return FlightsResponse(total=len(rows), flights=rows)
