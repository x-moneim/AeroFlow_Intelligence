"""State is internal; emitted dictionaries follow the shared JSON contracts."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4, uuid5


def utc_text(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset().total_seconds() != 0:
        raise ValueError("simulation timestamps must be UTC")
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class WeatherDecisions:
    arrivals: str = "UNKNOWN"
    departures: str = "UNKNOWN"
    enforcement_enabled: bool = True


@dataclass
class AircraftState:
    aircraft: dict
    arrival_flight: dict
    departure_flight: dict
    stage: str = "WAITING_ARRIVAL"
    gate_id: str | None = None
    segment_index: int = 0
    path_distance: float = 0.0
    phase: str = "APPROACH"
    on_ground: bool = False
    x: float = 0.0
    y: float = 0.0
    heading_deg: float = 0.0
    gate_arrival_at: datetime | None = None
    boarding_started: bool = False
    arrival_weather_hold_s: float = 0.0
    departure_weather_hold_s: float = 0.0

    @property
    def aircraft_id(self) -> str:
        return self.aircraft["aircraft_id"]

    @property
    def flight(self) -> dict:
        return self.departure_flight if self.stage in ("DEPARTING", "COMPLETE") else self.arrival_flight


@dataclass
class SimulationState:
    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    simulation_id: UUID = field(default_factory=uuid4)
    sequence: int = 0
    generated_count: int = 0
    aircraft: dict[str, AircraftState] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    next_generation_at: datetime | None = None

    def __post_init__(self) -> None:
        utc_text(self.now)
        if self.next_generation_at is None:
            self.next_generation_at = self.now

    def emit(self, event_type: str, data: dict) -> None:
        self.sequence += 1
        self.events.append({
            "schema_version": "1.0",
            "simulation_id": str(self.simulation_id),
            "event_id": str(uuid5(self.simulation_id, str(self.sequence))),
            "sequence": self.sequence,
            "event_type": event_type,
            "timestamp": utc_text(self.now),
            "data": data,
        })

    def lifecycle(self, aircraft: AircraftState, event_type: str, *,
                  departure: bool = False, gate_id: str | None = None,
                  reason: str | None = None) -> None:
        flight = aircraft.departure_flight if departure else aircraft.arrival_flight
        self.emit("FLIGHT_EVENT", {
            "aircraft_id": aircraft.aircraft_id,
            "flight_id": flight["flight_id"],
            "event_type": event_type,
            "gate_id": gate_id,
            "reason": reason,
            "estimated_time": None,
        })
