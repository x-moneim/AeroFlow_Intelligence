"""Contract validation for complete simulation event envelopes."""

import json
from pathlib import Path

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


def validate_payload(raw: bytes, validator: Draft202012Validator) -> tuple[dict | None, str | None]:
    try:
        event = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"invalid_json: {exc}"
    errors = sorted(validator.iter_errors(event), key=lambda item: list(map(str, item.path)))
    if errors:
        error = errors[0]
        location = ".".join(str(part) for part in error.absolute_path) or "$"
        return event, f"schema_validation: {location}: {error.message}"
    return event, None
