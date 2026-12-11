from datetime import date
from decimal import Decimal

from database import read_transaction
from errors import DataUnavailable
from models import (
    AirlinePerformance, CancellationCause, DailyTraffic, DelayCause, GatePerformance, HourlyTraffic,
    Period, StatisticsResponse, StatisticsSummary, WeatherImpact,
)
from repositories import statistics as repository
from services.filters import validate_range


def percentage(value: int | Decimal, total: int | Decimal) -> float | None:
    return float(100 * value / total) if total else None


def performance(row: dict) -> dict:
    measured = row["on_time_flights"] + row["delayed_flights"]
    completed = row["completed_flights"]
    return {
        "total_flights": row["total_flights"],
        "completed_flights": completed,
        "delayed_flights": row["delayed_flights"],
        "cancelled_flights": row["cancelled_flights"],
        "average_delay_min": row["average_delay_min"],
        "delay_rate": percentage(row["delayed_flights"], completed) if measured == completed else None,
        "on_time_rate": percentage(row["on_time_flights"], completed) if measured == completed else None,
    }


def statistics(start: date, end: date, airline_id: str | None) -> StatisticsResponse:
    validate_range(start, end)
    filters = {"start": start, "end": end, "airline_id": airline_id, "recent": False}
    with read_transaction() as connection:
        publication = repository.publication(connection)
        if publication is None:
            raise DataUnavailable("No successful statistics publication in mart.v_pipeline_runs")
        totals, *by_airline = repository.flight_counts(connection, filters)
        traffic = repository.traffic(connection, filters)
        causes = repository.causes(connection, filters)
        impact, *_ = repository.weather_impact(connection, filters)
        gates = repository.gates(connection, start, end, airline_id, publication["data_through"])

    weather_impact = WeatherImpact.model_validate({key: value for key, value in impact.items() if key != "date"})
    summary = StatisticsSummary(
        **performance(totals),
        cancellation_rate=percentage(totals["cancelled_flights"], totals["total_flights"]),
        weather_delay_rate=percentage(weather_impact.weather_delayed_flights, totals["completed_flights"]),
    )
    airlines = [AirlinePerformance(**performance(row), airline_id=row["airline_id"], airline_name=row["airline_name"])
                for row in by_airline]
    airlines.sort(key=lambda airline: (
        -(airline.delay_rate if airline.delay_rate is not None else -1),
        -(airline.average_delay_min if airline.average_delay_min is not None else -1),
        airline.airline_id,
    ))
    return StatisticsResponse(
        period=Period(start_date=start, end_date=end), updated_at=publication["updated_at"], summary=summary,
        daily_traffic=[DailyTraffic(date=row["date"], arrivals=row["arrivals"], departures=row["departures"])
                       for row in traffic if row["date"] is not None],
        hourly_traffic=[HourlyTraffic(hour=row["hour"], arrivals=row["arrivals"], departures=row["departures"])
                        for row in traffic if row["hour"] is not None],
        airline_performance=airlines,
        delay_causes=[DelayCause(reason=row["reason"], flight_count=row["flight_count"],
                                 total_delay_min=row["total_delay_min"])
                      for row in causes if row["status"] == "COMPLETED"],
        cancellation_causes=[CancellationCause(reason=row["reason"], flight_count=row["flight_count"])
                             for row in causes if row["status"] == "CANCELLED"],
        gate_performance=[GatePerformance(**row, utilization_rate=percentage(row["occupied_minutes"],
                                                                           row["available_minutes"]))
                          for row in gates],
        weather_impact=weather_impact,
    )
