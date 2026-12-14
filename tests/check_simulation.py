"""Deterministic checks for lifecycle events, resource locks, queue and weather holds."""

from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
from uuid import UUID

from jsonschema import Draft202012Validator, FormatChecker, RefResolver

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "simulation"))
from config import Config  # noqa: E402
from main import Simulation  # noqa: E402
from models import SimulationState, WeatherDecisions  # noqa: E402


def check_waiting_capacity() -> None:
    simulation = Simulation(Config(generation_interval_s=1))
    allowed = WeatherDecisions(arrivals="ALLOWED", departures="ALLOWED")
    hold = WeatherDecisions(arrivals="ON_HOLD", departures="ALLOWED")
    simulation.step(allowed)
    moving_id = next(iter(simulation.state.aircraft))

    events = []
    for _ in range(120):
        events.extend(simulation.step(hold))
        assert sum(a.stage == "WAITING_ARRIVAL" for a in simulation.state.aircraft.values()) <= 10

    waiting_ids = {a.aircraft_id for a in simulation.state.aircraft.values() if a.stage == "WAITING_ARRIVAL"}
    assert len(waiting_ids) == 10
    assert sum(e["event_type"] == "AIRCRAFT_CREATED" for e in events) == 10
    assert sum(e["event_type"] == "FLIGHT_CREATED" for e in events) == 20
    assert any(e["event_type"] == "FLIGHT_EVENT" and e["data"]["event_type"] == "LANDED"
               and e["data"]["aircraft_id"] == moving_id for e in events)

    simulation.step(allowed)
    assert waiting_ids <= simulation.state.aircraft.keys()
    resumed = simulation.step(allowed)
    assert [e["event_type"] for e in resumed[:3]] == ["AIRCRAFT_CREATED", "FLIGHT_CREATED", "FLIGHT_CREATED"]
    assert sum(e["event_type"] == "AIRCRAFT_CREATED" for e in resumed) == 1


def check_weather_switch() -> None:
    simulation = Simulation(Config(generation_interval_s=3600, movement_speed_map_units_s=120,
                                   gate_duration_s=4))
    hold = WeatherDecisions(arrivals="ON_HOLD", departures="ON_HOLD")
    for _ in range(1200):
        simulation.step(hold)
    aircraft = next(iter(simulation.state.aircraft.values()))
    assert aircraft.stage == "WAITING_ARRIVAL"
    assert aircraft.arrival_weather_hold_s == 1200

    disabled = replace(hold, enforcement_enabled=False)
    events = []
    for _ in range(200):
        events.extend(simulation.step(disabled))
    lifecycle = [event["data"] for event in events if event["event_type"] == "FLIGHT_EVENT"]
    assert {"LANDED", "TAKEOFF"} <= {event["event_type"] for event in lifecycle}
    assert [event["reason"] for event in lifecycle if event["event_type"] == "FLIGHT_DELAYED"] == ["OTHER", "OTHER"]
    assert aircraft.arrival_weather_hold_s == 1200 and aircraft.departure_weather_hold_s == 0


def main() -> None:
    check_waiting_capacity()
    check_weather_switch()
    schema_path = ROOT / "contracts/events/simulation-event.schema.json"
    schema = json.loads(schema_path.read_text())
    validator = Draft202012Validator(schema, resolver=RefResolver(
        base_uri=schema_path.as_uri(), referrer=schema), format_checker=FormatChecker())
    simulation = Simulation(Config(generation_interval_s=2, movement_speed_map_units_s=120,
                                   gate_duration_s=4, update_interval_s=1, random_seed=7),
                            SimulationState(now=datetime(2026, 1, 1, tzinfo=timezone.utc),
                                            simulation_id=UUID("11111111-1111-1111-1111-111111111111")))
    events = []
    weather = WeatherDecisions(arrivals="ALLOWED", departures="ALLOWED")
    queued = False
    independent_runways = False
    for _ in range(400):
        tick = simulation.step(weather)
        events.extend(tick)
        position_ids = [e["data"]["aircraft_id"] for e in tick
                        if e["event_type"] == "AIRCRAFT_POSITION_UPDATED"]
        assert len(position_ids) == len(set(position_ids))
        queued |= any(a.stage == "WAITING_ARRIVAL" and a.gate_id for a in simulation.state.aircraft.values())
        locks = simulation.resources.locks
        independent_runways |= "RWY_ARR" in locks and "RWY_DEP" in locks and locks["RWY_ARR"] != locks["RWY_DEP"]
        for aircraft in simulation.state.aircraft.values():
            if aircraft.stage in ("ARRIVING", "DEPARTING"):
                segment = simulation.movement._segments(aircraft)[aircraft.segment_index]
                assert all(locks[resource] == aircraft.aircraft_id
                           for resource in simulation.airport.path(segment)["resources"])
    assert queued and independent_runways
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))
    assert len({e["event_id"] for e in events}) == len(events)
    for event in events:
        validator.validate(event)
    by_aircraft = defaultdict(list)
    owners = {}
    for event in events:
        data = event["data"]
        by_aircraft[data["aircraft_id"]].append(event)
        if event["event_type"] == "FLIGHT_EVENT":
            if data["event_type"] == "GATE_RESERVED":
                assert data["gate_id"] not in owners
                owners[data["gate_id"]] = data["aircraft_id"]
            if data["event_type"] == "GATE_RELEASED":
                assert owners.pop(data["gate_id"]) == data["aircraft_id"]
    completed = [records for records in by_aircraft.values() if any(
        e["event_type"] == "FLIGHT_EVENT" and e["data"]["event_type"] == "RADAR_EXITED" for e in records)]
    assert completed
    records = completed[0]
    lifecycle = [e["data"]["event_type"] for e in records if e["event_type"] == "FLIGHT_EVENT"]
    assert lifecycle == ["GATE_RESERVED", "RADAR_ENTERED", "LANDED", "GATE_OCCUPIED",
                         "BOARDING_STARTED", "GATE_RELEASED", "TAKEOFF", "RADAR_EXITED"]
    flights = [e["data"] for e in records if e["event_type"] == "FLIGHT_CREATED"]
    assert {f["direction"] for f in flights} == {"ARRIVAL", "DEPARTURE"}
    assert len({f["flight_id"] for f in flights}) == 2
    positions = [e["data"] for e in records if e["event_type"] == "AIRCRAFT_POSITION_UPDATED"]
    gate = next(p for p in positions if p["flight_phase"] == "AT_GATE")
    departure = next(p for p in positions if p["path_variant"] == "departure")
    assert (gate["x"], gate["y"]) == (departure["x"], departure["y"])
    assert (departure["heading_deg"] - gate["heading_deg"]) % 360 == 180
    assert positions[-1]["flight_phase"] == "EXITED"
    print(f"PASS: {len(events)} valid events, bounded queue, complete lifecycle, and independent resource locks")


if __name__ == "__main__":
    main()
