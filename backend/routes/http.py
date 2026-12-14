import re
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter
from pydantic import BeforeValidator, WithJsonSchema

from models import (
    AirportOverviewResponse, AirportResponse, Direction, ErrorResponse, FlightDetailsResponse, FlightStatus,
    FlightTrackResponse, FlightsResponse, HealthResponse, RadarResponse, StatisticsResponse,
    WeatherCurrentResponse, WeatherEnforcementSetting, WeatherHistoryResponse,
)
from services import airport, flights, settings, statistics, weather

router = APIRouter()
api = APIRouter(prefix="/api", responses={
    400: {"model": ErrorResponse, "description": "Invalid date range or filter"},
    503: {"model": ErrorResponse, "description": "Published data unavailable"},
})
flight_errors = {404: {"model": ErrorResponse, "description": "Flight not found"}}


def calendar_date(value: str) -> str:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Use an airport-local date in YYYY-MM-DD format")
    return value


def utc_timestamp(value: str) -> str:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z", value):
        raise ValueError("Use an ISO-8601 UTC timestamp ending in Z")
    return value


CalendarDate = Annotated[date, BeforeValidator(calendar_date)]
UtcTimestamp = Annotated[datetime, BeforeValidator(utc_timestamp),
                         WithJsonSchema({"type": "string", "format": "date-time", "pattern": "Z$"})]


@router.get("/health", operation_id="health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@api.get("/airport", operation_id="airportResponse")
def airport_layout() -> AirportResponse:
    return airport.airport()


@api.get("/radar/aircraft", operation_id="radarResponse")
def radar_aircraft() -> RadarResponse:
    return airport.radar()


@api.get("/flights", operation_id="flightsResponse")
def flight_list(
    date: CalendarDate | None = None, direction: Direction | None = None, status: FlightStatus | None = None,
    airline_id: str | None = None,
) -> FlightsResponse:
    return flights.list_flights(date, direction, status, airline_id)


@api.get("/flights/{flight_id}", operation_id="flightDetailsResponse", responses=flight_errors)
def flight_details(flight_id: str) -> FlightDetailsResponse:
    return flights.details(flight_id)


@api.get("/flights/{flight_id}/track", operation_id="flightTrackResponse", responses=flight_errors)
def flight_track(
    flight_id: str, start_time: UtcTimestamp | None = None, end_time: UtcTimestamp | None = None,
) -> FlightTrackResponse:
    return flights.track(flight_id, start_time, end_time)


@api.get("/weather/current", operation_id="weatherCurrentResponse")
def weather_current() -> WeatherCurrentResponse:
    return weather.current()


@api.get("/weather/history", operation_id="weatherHistoryResponse")
def weather_history(start_date: CalendarDate | None = None, end_date: CalendarDate | None = None) -> WeatherHistoryResponse:
    return weather.history(start_date, end_date)


@api.get("/settings/weather-enforcement", operation_id="getWeatherEnforcement")
def get_weather_enforcement() -> WeatherEnforcementSetting:
    return settings.weather_enforcement()


@api.put("/settings/weather-enforcement", operation_id="setWeatherEnforcement", responses={
    400: {"model": ErrorResponse, "description": "Invalid weather enforcement setting"},
})
def set_weather_enforcement(setting: WeatherEnforcementSetting) -> WeatherEnforcementSetting:
    return settings.set_weather_enforcement(setting)


@api.get("/airport/overview", operation_id="airportOverviewResponse")
def airport_overview() -> AirportOverviewResponse:
    return airport.overview()


@api.get("/statistics", operation_id="statisticsResponse")
def airport_statistics(start_date: CalendarDate, end_date: CalendarDate,
                       airline_id: str | None = None) -> StatisticsResponse:
    return statistics.statistics(start_date, end_date, airline_id)


router.include_router(api)
