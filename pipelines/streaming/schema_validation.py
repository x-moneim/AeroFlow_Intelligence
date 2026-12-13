"""Contract validation for complete simulation event envelopes."""

import json
import math
from datetime import datetime
from pathlib import Path
from uuid import UUID

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource


HERE = Path(__file__).resolve().parent
ROOT = next(parent for parent in HERE.parents if (parent / "contracts").is_dir())
EVENT_SCHEMA_PATH = ROOT / "contracts" / "events" / "simulation-event.schema.json"
ENTITY_SCHEMA_PATH = ROOT / "contracts" / "data" / "entities.schema.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def make_validator() -> Draft202012Validator:
    event_schema = _load(EVENT_SCHEMA_PATH)
    entity_schema = _load(ENTITY_SCHEMA_PATH)
    # The envelope schema has no $id; supply its local file URI as its base so
    # ../data/entities.schema.json resolves from the checked-in contract location.
    event_schema["$id"] = EVENT_SCHEMA_PATH.as_uri()
    registry = Registry().with_resource(
        EVENT_SCHEMA_PATH.as_uri(), Resource.from_contents(event_schema)
    ).with_resource(
        ENTITY_SCHEMA_PATH.as_uri(), Resource.from_contents(entity_schema)
    )
    return Draft202012Validator(
        event_schema, registry=registry, format_checker=FormatChecker()
    )


def _reject_constant(value: str):
    raise ValueError(f"non-finite JSON number {value}")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        _reject_constant(value)
    return number


def _unique_properties(pairs: list[tuple]) -> dict:
    properties = dict(pairs)
    if len(properties) != len(pairs):
        raise ValueError("duplicate JSON property")
    return properties


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate_payload(
    raw: bytes | None, key: bytes | None, validator: Draft202012Validator,
) -> tuple[dict | None, str | None]:
    if raw is None:
        return None, "invalid_json: null Kafka value"
    try:
        event = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant,
                           parse_float=_finite_float, object_pairs_hook=_unique_properties)
    except (ValueError, RecursionError) as exc:
        return None, f"invalid_json: {exc}"
    error = next(validator.iter_errors(event), None)
    if error is not None:
        location = ".".join(str(part) for part in error.absolute_path) or "$"
        return None, f"schema_validation: {location}: {error.message}"

    data = event["data"]
    try:
        for field, value in data.items():
            if isinstance(value, str):
                if "\x00" in value:
                    raise ValueError(f"{field} contains a NUL character")
                value.encode("utf-8")
        utc(event["timestamp"])
        for field in ("scheduled_departure", "scheduled_arrival", "estimated_time"):
            if data.get(field) is not None:
                utc(data[field])
    except ValueError as exc:
        return None, f"invalid_event_value: {exc}"

    if key is None:
        return None, "invalid_kafka_key: key is missing"
    if key != data["aircraft_id"].encode("utf-8"):
        return None, "invalid_kafka_key: key does not match aircraft_id"

    event["event_id"] = str(UUID(event["event_id"]))
    event["simulation_id"] = str(UUID(event["simulation_id"]))
    event["sequence"] = int(event["sequence"])
    if event["sequence"] > 2**63 - 1:
        return None, "invalid_event_value: sequence exceeds PostgreSQL bigint range"
    return event, None
