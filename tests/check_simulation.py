"""Deterministic checks for lifecycle events, resource locks, queue and weather holds."""

from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from itertools import combinations
from math import hypot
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
from resource_manager import ResourceManager  # noqa: E402


def check_movement_safety(simulation: Simulation) -> None:
    owners = {}
    active = []
    for aircraft in simulation.state.aircraft.values():
        if aircraft.stage == "WAITING_ARRIVAL":
            assert aircraft.gate_id is None
            continue
        active.append(aircraft)
        if aircraft.stage == "AT_GATE":
            assert simulation.resources.gates[aircraft.gate_id] == aircraft.aircraft_id
            assert aircraft.gate_id in simulation.resources.occupied
            continue
        segment = simulation.movement._segments(aircraft)[aircraft.segment_index]
        distances = simulation.airport.distances(segment)
        edge = max(segment["from_index"], bisect_left(distances, aircraft.path_distance) - 1)
        for block in simulation.airport.movement_blocks(segment, edge):
            assert block not in owners, block
            owners[block] = aircraft.aircraft_id
    assert simulation.resources.locks == owners
    for first, second in combinations(active, 2):
        assert hypot(first.x - second.x, first.y - second.y) >= 80


def check_block_handoff() -> None:
    resources = ResourceManager([])
    assert resources.transfer("first", ("APRON_G01",))
    assert resources.transfer("first", ("DEPARTURE_TAXI",))
    assert not resources.transfer("second", ("ARRIVAL_TAXI", "APRON_G01"))
    assert resources.locks == {"DEPARTURE_TAXI": "first"}
    resources.begin_tick()
    assert resources.transfer("second", ("ARRIVAL_TAXI", "APRON_G01"))


def check_ground_concurrency() -> None:
    simulation = Simulation(Config())
    allowed = WeatherDecisions(arrivals="ALLOWED", departures="ALLOWED")
    assigned = Counter()
    separate_apron_movements = False
    concurrent_ticks = longest_concurrent = peak_ground = 0

    for _ in range(1200):
        tick = simulation.step(allowed)
        check_movement_safety(simulation)
        assigned.update(e["data"]["gate_id"] for e in tick if e["event_type"] == "FLIGHT_EVENT"
                        and e["data"]["event_type"] == "GATE_RESERVED")
        moving = {e["data"]["aircraft_id"] for e in tick if e["event_type"] == "AIRCRAFT_POSITION_UPDATED"
                  and e["data"]["speed_kmh"] > 0}
        apron_owners = {owner for block, owner in simulation.resources.locks.items() if block.startswith("APRON_")}
        separate_apron_movements |= len(moving & apron_owners) >= 2
        ground = sum(aircraft.on_ground for aircraft in simulation.state.aircraft.values())
        concurrent_ticks = concurrent_ticks + 1 if ground >= 4 else 0
        longest_concurrent = max(longest_concurrent, concurrent_ticks)
        peak_ground = max(peak_ground, ground)

    assert longest_concurrent >= 30 and separate_apron_movements
    assert set(assigned) == set(simulation.airport.gates)
    assert max(assigned.values()) - min(assigned.values()) <= 1
    print(f"PASS: peak {peak_ground} ground aircraft, {longest_concurrent} consecutive ticks with four or more, "
          f"and concurrent apron movement across six balanced gates")


def check_departure_hold_recovery() -> None:
    simulation = Simulation(Config(generation_interval_s=3))
    hold = WeatherDecisions(arrivals="ALLOWED", departures="ON_HOLD")
    for _ in range(390):
        simulation.step(hold)
        check_movement_safety(simulation)
    assert simulation.resources.occupied == simulation.airport.gates.keys()
    assert all(a.stage in ("AT_GATE", "WAITING_ARRIVAL") for a in simulation.state.aircraft.values())
    waiting = [a.aircraft_id for a in simulation.state.aircraft.values() if a.stage == "WAITING_ARRIVAL"]
    assert len(waiting) == simulation.config.max_waiting_aircraft

    simulation.state.next_generation_at = simulation.state.now + timedelta(hours=1)
    allowed = replace(hold, departures="ALLOWED")
    entered = []
    for _ in range(960):
        for event in simulation.step(allowed):
            if event["event_type"] == "FLIGHT_EVENT" and event["data"]["event_type"] == "RADAR_ENTERED":
                entered.append(event["data"]["aircraft_id"])
        check_movement_safety(simulation)
        if not simulation.state.aircraft:
            break
    assert entered == waiting and not simulation.state.aircraft
    assert not simulation.resources.occupied and not any(simulation.resources.gates.values())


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
    check_block_handoff()
    check_ground_concurrency()
    check_departure_hold_recovery()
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
        queued |= any(a.stage == "WAITING_ARRIVAL" for a in simulation.state.aircraft.values())
        locks = simulation.resources.locks
        independent_runways |= "RWY_ARR" in locks and "RWY_DEP" in locks and locks["RWY_ARR"] != locks["RWY_DEP"]
        check_movement_safety(simulation)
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
