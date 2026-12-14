"""Focused contract and V2 reference validation; requires jsonschema and PyYAML."""

import json
from datetime import datetime
from math import hypot
from pathlib import Path
from urllib.parse import unquote

import yaml
from jsonschema import Draft202012Validator, FormatChecker, RefResolver

ROOT = Path(__file__).resolve().parents[1]
load = lambda path: json.loads((ROOT / path).read_text(encoding="utf-8"))
checker = FormatChecker()


def validate(schema: dict, value: object) -> None:
    Draft202012Validator(schema, format_checker=checker).validate(value)


def check_refs(document: object, source: Path) -> None:
    if isinstance(document, dict):
        reference = document.get("$ref")
        if reference is not None:
            location, _, pointer = reference.partition("#")
            target = (source.parent / location).resolve() if location else source
            assert target.is_file(), f"missing reference file: {reference}"
            value = yaml.safe_load(target.read_text(encoding="utf-8"))
            for part in pointer.removeprefix("/").split("/") if pointer else []:
                value = value[unquote(part.replace("~1", "/").replace("~0", "~"))]
        for child in document.values():
            check_refs(child, source)
    elif isinstance(document, list):
        for child in document:
            check_refs(child, source)


def main() -> None:
    layout = load("database/seed/airport_layout.json")
    paths = load("database/seed/paths.json")
    airline_seed = load("database/seed/airlines.json")
    entities = load("contracts/data/entities.schema.json")
    examples = load("contracts/examples/entities.json")
    events = load("contracts/examples/events.json")
    for name in ("entities", "airport-layout", "paths"):
        Draft202012Validator.check_schema(load(f"contracts/data/{name}.schema.json"))
    event_path = ROOT / "contracts/events/simulation-event.schema.json"
    event_schema = load("contracts/events/simulation-event.schema.json")
    Draft202012Validator.check_schema(event_schema)
    validate(load("contracts/data/airport-layout.schema.json"), layout)
    validate(load("contracts/data/paths.schema.json"), paths)
    for name, example in examples.items():
        validate(entities["$defs"][name], example)
    for airline in airline_seed:
        validate(entities["$defs"]["Airline"], airline)
    event_validator = Draft202012Validator(event_schema,
        resolver=RefResolver(base_uri=event_path.as_uri(), referrer=event_schema), format_checker=checker)
    for event in events:
        event_validator.validate(event)
    assert len({event["event_id"] for event in events}) == len(events)
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert [event["event_type"] for event in events] == [
        "AIRCRAFT_CREATED", "FLIGHT_CREATED", "AIRCRAFT_POSITION_UPDATED", "FLIGHT_EVENT"]
    assert len({airline["airline_id"] for airline in airline_seed}) == len(airline_seed)
    assert examples["Aircraft"]["airline_id"] in {airline["airline_id"] for airline in airline_seed}
    assert examples["Flight"]["aircraft_id"] == examples["Aircraft"]["aircraft_id"]
    assert examples["Flight"]["passenger_count"] <= examples["Aircraft"]["passenger_capacity"]
    assert datetime.fromisoformat(examples["Flight"]["scheduled_departure"].replace("Z", "+00:00")) <= datetime.fromisoformat(examples["Flight"]["scheduled_arrival"].replace("Z", "+00:00"))
    assert examples["Tracking"]["flight_id"] == examples["Flight"]["flight_id"]
    assert examples["Tracking"]["gate_id"] in {gate["gate_id"] for gate in layout["gates"]}

    lookup = {(path["path_id"], path["variant"]): path for path in paths["paths"]}
    assert len(lookup) == 16 and len({key[0] for key in lookup}) == 10
    assert len(layout["runways"]) == 2 and len(layout["gates"]) == 6
    assert layout["coordinate_system"]["type"] == paths["coordinate_system"] == "LOCAL_XY"
    zone = layout["radar_zone"]
    for path in paths["paths"]:
        waypoints = path["waypoints"]
        assert abs(waypoints[-1]["distance"] - path["length"]) < 0.02
        assert all(0 <= index < len(waypoints) for index in path["segment_end_indices"])
        assert all(0 <= marker["index"] < len(waypoints) for marker in path.get("phase_markers", []))
        for point in waypoints:
            assert ((point["x"] - zone["cx"]) / zone["rx"]) ** 2 + ((point["y"] - zone["cy"]) / zone["ry"]) ** 2 <= 1.0001
        for first, second in zip(waypoints, waypoints[1:]):
            assert second["distance"] >= first["distance"]
            assert hypot(second["x"] - first["x"], second["y"] - first["y"]) <= paths["max_waypoint_spacing"] + 0.02
    for route in layout["route_templates"]:
        assert route["gate_id"] in {gate["gate_id"] for gate in layout["gates"]}
        for direction in ("arrival", "departure"):
            for segment in route[direction]:
                path = lookup[(segment["path_id"], segment["variant"])]
                assert 0 <= segment["from_index"] <= segment["to_index"] < len(path["waypoints"])
    track = examples["Tracking"]
    selected = lookup[(track["path_id"], track["path_variant"])]
    assert track["path_distance"] <= selected["length"]
    spec = yaml.safe_load((ROOT / "contracts/api/public.openapi.yaml").read_text())
    assert spec["openapi"] == "3.1.0" and len(spec["paths"]) == 11
    assert {"get", "put"} == spec["paths"]["/api/settings/weather-enforcement"].keys()
    assert spec["x-websocket"]["path"] == "/ws/live"
    check_refs(spec, ROOT / "contracts/api/public.openapi.yaml")
    topic = yaml.safe_load((ROOT / "contracts/events/topic.yaml").read_text())
    assert topic["topic"] == "aeroflow.simulation.events.v1" and topic["partitions"] == 1
    print(f"PASS: {len(examples)} entity examples, {len(events)} event examples, 2 exact V2 reference files, route geometry, OpenAPI and topic config")


if __name__ == "__main__":
    main()
