from datetime import date

from database import read_transaction
from errors import DataUnavailable
from models import (
    AffectedFlight, DailyImpact, TriggeredRule, WeatherCurrentResponse, WeatherHistoryResponse, WeatherImpact,
    WeatherObservation, WeatherOperations,
)
from repositories import statistics as statistics_repository
from repositories import weather as repository
from services.filters import validate_range


def current() -> WeatherCurrentResponse:
    with read_transaction() as connection:
        row = repository.current(connection)
        if row is None:
            raise DataUnavailable("Published current weather unavailable")
        if not row["fresh"]:
            return WeatherCurrentResponse(observation=None, risk_level="UNKNOWN", triggered_rules=[],
                                          operations=WeatherOperations(arrivals="UNKNOWN", departures="UNKNOWN"),
                                          affected_flights=[])

        rules = row["triggered_rules"]
        risk_by_direction = {}
        if row["risk_level"] in ("WARNING", "CRITICAL"):
            for rule in rules:
                directions = ("ARRIVAL", "DEPARTURE") if rule["direction"] == "BOTH" else (rule["direction"],)
                for direction in directions:
                    if risk_by_direction.get(direction) != "CRITICAL":
                        risk_by_direction[direction] = rule["severity"]
        exposed = repository.exposed_flights(connection, list(risk_by_direction)) if risk_by_direction else []

    return WeatherCurrentResponse(
        observation=WeatherObservation.model_validate({field: row[field] for field in WeatherObservation.model_fields}),
        risk_level=row["risk_level"],
        operations=WeatherOperations(arrivals=row["arrivals"], departures=row["departures"]),
        triggered_rules=[TriggeredRule.model_validate({field: rule[field] for field in TriggeredRule.model_fields})
                         for rule in rules],
        affected_flights=[AffectedFlight(**flight, risk_level=risk_by_direction[flight["direction"]], reason="WEATHER")
                          for flight in exposed],
    )


def history(start: date | None, end: date | None) -> WeatherHistoryResponse:
    validate_range(start, end)
    with read_transaction() as connection:
        observations = repository.history(connection, start, end)
        impact, *daily = statistics_repository.weather_impact(
            connection, {"start": start, "end": end, "airline_id": None, "recent": start is None and end is None},
        )

    return WeatherHistoryResponse(
        observations=observations,
        impact_summary=WeatherImpact.model_validate({field: impact[field] for field in WeatherImpact.model_fields}),
        daily_impact=[DailyImpact.model_validate({field: row[field] for field in DailyImpact.model_fields})
                      for row in daily],
    )
