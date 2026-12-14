"""Typed public response shapes for the published mart data."""

from datetime import date, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer, StrictBool, model_validator


def utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be UTC")
    return value


UtcDateTime = Annotated[datetime, AfterValidator(utc), PlainSerializer(
    lambda value: value.isoformat().replace("+00:00", "Z"), return_type=str, when_used="json")]
NonNegativeInt = Annotated[int, Field(ge=0)]
NonNegativeFloat = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
MapX = Annotated[float, Field(ge=0, le=6000, allow_inf_nan=False)]
MapY = Annotated[float, Field(ge=0, le=3600, allow_inf_nan=False)]
Heading = Annotated[float, Field(ge=0, lt=360, allow_inf_nan=False)]
Direction = Literal["ARRIVAL", "DEPARTURE"]
Reason = Literal["WEATHER", "TECHNICAL", "GATE_CONFLICT", "OTHER", "UNKNOWN"]
Risk = Literal["NORMAL", "WARNING", "CRITICAL", "UNKNOWN"]
Operation = Literal["ALLOWED", "ON_HOLD", "UNKNOWN"]
FlightStatus = Literal["SCHEDULED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]
DelayStatus = Literal["ON_TIME", "DELAYED", "UNKNOWN"]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HealthResponse(ContractModel):
    status: Literal["ok"]


class ErrorResponse(ContractModel):
    detail: str


class Airline(ContractModel):
    airline_id: str
    name: str
    code: str
    country: str


class Aircraft(ContractModel):
    aircraft_id: str
    airline_id: str
    registration: str
    model: str
    passenger_capacity: NonNegativeInt


class Flight(ContractModel):
    flight_id: str
    aircraft_id: str
    flight_number: str
    direction: Direction
    origin_airport: str
    destination_airport: str
    scheduled_departure: UtcDateTime
    scheduled_arrival: UtcDateTime
    gate_id: str | None
    passenger_count: NonNegativeInt

    @model_validator(mode="after")
    def ordered_schedule(self):
        if self.scheduled_departure > self.scheduled_arrival:
            raise ValueError("scheduled_departure must not follow scheduled_arrival")
        return self


class Tracking(ContractModel):
    aircraft_id: str
    flight_id: str
    x: MapX
    y: MapY
    heading_deg: Heading
    altitude_m: NonNegativeFloat
    speed_kmh: NonNegativeFloat
    flight_phase: Literal["APPROACH", "LANDED", "TAXI_TO_GATE", "AT_GATE", "BOARDING", "TAXI_TO_RUNWAY", "TAKEOFF", "DEPARTING", "EXITED"]
    on_ground: bool
    path_id: str | None
    path_variant: Literal["forward", "arrival", "departure"] | None
    path_distance: NonNegativeFloat | None
    gate_id: str | None


class TrackingAt(Tracking):
    timestamp: UtcDateTime


class GateState(ContractModel):
    gate_id: str
    status: Literal["AVAILABLE", "RESERVED", "OCCUPIED", "CONFLICT"]
    aircraft_id: str | None
    flight_id: str | None
    reserved_at: UtcDateTime | None
    occupied_at: UtcDateTime | None


class WeatherObservation(ContractModel):
    airport_id: str
    timestamp: UtcDateTime
    temperature_c: float | None
    wind_speed_kmh: NonNegativeFloat | None
    wind_direction_deg: Heading | None
    visibility_km: NonNegativeFloat | None
    precipitation_mm: NonNegativeFloat | None
    humidity_pct: Percent | None
    weather_condition: str | None


class AirportResponse(ContractModel):
    layout: dict[str, Any]
    paths: dict[str, Any]


class RadarResponse(ContractModel):
    simulation_id: UUID | None
    last_sequence: NonNegativeInt | None
    updated_at: UtcDateTime | None
    aircraft: list[TrackingAt]
    gates: list[GateState]


class FlightDetailsResponse(ContractModel):
    aircraft: Aircraft
    airline: Airline
    flight: Flight
    tracking: TrackingAt | None
    status: FlightStatus
    delay_status: DelayStatus
    delay_minutes: float | None
    estimated_time: UtcDateTime | None
    actual_arrival: UtcDateTime | None
    actual_departure: UtcDateTime | None

    @model_validator(mode="after")
    def consistent_identity(self):
        if self.flight.aircraft_id != self.aircraft.aircraft_id:
            raise ValueError("flight does not belong to aircraft")
        if self.aircraft.airline_id != self.airline.airline_id:
            raise ValueError("aircraft does not belong to airline")
        if self.flight.passenger_count > self.aircraft.passenger_capacity:
            raise ValueError("passenger_count exceeds capacity")
        if self.tracking and (self.tracking.flight_id != self.flight.flight_id or self.tracking.aircraft_id != self.aircraft.aircraft_id):
            raise ValueError("tracking identity differs from flight")
        return self


class Point(ContractModel):
    x: MapX
    y: MapY


class TrackPoint(Point):
    timestamp: UtcDateTime


class FlightTrackResponse(ContractModel):
    flight_id: str
    planned_route: list[Point]
    actual_track: list[TrackPoint]


class TriggeredRule(ContractModel):
    rule_id: str
    parameter: str
    observed_value: float
    threshold: float
    severity: Literal["WARNING", "CRITICAL"]


class AffectedFlight(ContractModel):
    flight_id: str
    flight_number: str
    direction: Direction
    risk_level: Risk
    reason: Reason


class WeatherOperations(ContractModel):
    arrivals: Operation
    departures: Operation


class WeatherEnforcementSetting(ContractModel):
    enabled: StrictBool


class WeatherCurrentResponse(ContractModel):
    observation: WeatherObservation | None
    risk_level: Risk
    operations: WeatherOperations
    triggered_rules: list[TriggeredRule]
    affected_flights: list[AffectedFlight]


class WeatherHistoryItem(WeatherObservation):
    risk_level: Risk


class WeatherImpact(ContractModel):
    weather_delayed_flights: NonNegativeInt
    weather_cancelled_flights: NonNegativeInt
    average_weather_delay_min: float | None


class DailyImpact(ContractModel):
    date: date
    weather_delayed_flights: NonNegativeInt
    weather_cancelled_flights: NonNegativeInt


class WeatherHistoryResponse(ContractModel):
    observations: list[WeatherHistoryItem]
    impact_summary: WeatherImpact
    daily_impact: list[DailyImpact]


class AirportAlert(ContractModel):
    type: str
    message: str
    gate_id: str | None
    flight_id: str | None


class AirportOverviewResponse(ContractModel):
    airport_id: str
    date: date
    updated_at: UtcDateTime
    aircraft_at_airport: NonNegativeInt
    aircraft_in_radar: NonNegativeInt
    airborne_aircraft: NonNegativeInt
    daily_arrivals: NonNegativeInt = Field(description="Distinct flights by scheduled arrival on the airport-local date.")
    daily_departures: NonNegativeInt = Field(description="Distinct flights by scheduled departure on the airport-local date.")
    daily_actual_arrivals: NonNegativeInt = Field(
        description="Distinct arriving flights whose earliest accepted LANDED event falls on the airport-local date.",
    )
    daily_actual_departures: NonNegativeInt = Field(
        description="Distinct departing flights whose earliest accepted TAKEOFF event falls on the airport-local date.",
    )
    delayed_flights: NonNegativeInt
    cancelled_flights: NonNegativeInt
    available_gates: NonNegativeInt
    occupied_gates: NonNegativeInt
    gate_conflicts: NonNegativeInt
    gates: list[GateState]
    alerts: list[AirportAlert]


class FlightListItem(ContractModel):
    flight_id: str
    flight_number: str
    airline_name: str
    direction: Direction
    origin_airport: str
    destination_airport: str
    scheduled_time: UtcDateTime
    estimated_time: UtcDateTime | None
    actual_time: UtcDateTime | None
    flight_status: FlightStatus
    delay_status: DelayStatus
    delay_minutes: float | None
    gate_id: str | None


class FlightsResponse(ContractModel):
    total: NonNegativeInt
    flights: list[FlightListItem]


class Period(ContractModel):
    start_date: date
    end_date: date


class StatisticsSummary(ContractModel):
    total_flights: NonNegativeInt
    completed_flights: NonNegativeInt
    delayed_flights: NonNegativeInt
    cancelled_flights: NonNegativeInt
    average_delay_min: float | None
    on_time_rate: Percent | None
    delay_rate: Percent | None
    cancellation_rate: Percent | None
    weather_delay_rate: Percent | None


class DailyTraffic(ContractModel):
    date: date
    arrivals: NonNegativeInt
    departures: NonNegativeInt


class HourlyTraffic(ContractModel):
    hour: Annotated[int, Field(ge=0, le=23)]
    arrivals: NonNegativeInt
    departures: NonNegativeInt


class AirlinePerformance(ContractModel):
    airline_id: str
    airline_name: str
    total_flights: NonNegativeInt
    completed_flights: NonNegativeInt
    delayed_flights: NonNegativeInt
    cancelled_flights: NonNegativeInt
    average_delay_min: float | None
    delay_rate: Percent | None
    on_time_rate: Percent | None


class DelayCause(ContractModel):
    reason: Reason
    flight_count: NonNegativeInt
    total_delay_min: NonNegativeFloat


class CancellationCause(ContractModel):
    reason: Reason
    flight_count: NonNegativeInt


class GatePerformance(ContractModel):
    gate_id: str
    total_assignments: NonNegativeInt
    occupied_minutes: NonNegativeFloat
    available_minutes: NonNegativeFloat
    average_occupancy_min: NonNegativeFloat | None
    utilization_rate: Percent | None
    conflict_count: NonNegativeInt


class StatisticsResponse(ContractModel):
    period: Period
    updated_at: UtcDateTime
    summary: StatisticsSummary
    daily_traffic: list[DailyTraffic]
    hourly_traffic: list[HourlyTraffic]
    airline_performance: list[AirlinePerformance]
    delay_causes: list[DelayCause]
    cancellation_causes: list[CancellationCause]
    gate_performance: list[GatePerformance]
    weather_impact: WeatherImpact
