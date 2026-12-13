"""Contract-backed weather quality checks and quarantine classification."""

import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = next(parent for parent in Path(__file__).resolve().parents if
            (parent / "contracts" / "data" / "entities.schema.json").is_file())
SCHEMA_PATH = ROOT / "contracts" / "data" / "entities.schema.json"
ENTITY_SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(
    ENTITY_SCHEMA["$defs"]["WeatherObservation"], format_checker=FormatChecker()
)


def validate_observations(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    valid, rejected = [], []
    for row in rows:
        reason = None
        for field in ("temperature_c", "wind_speed_kmh", "wind_direction_deg", "visibility_km",
                      "precipitation_mm", "humidity_pct"):
            value = row.get(field)
            try:
                finite = not isinstance(value, (int, float)) or math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                reason = f"non_finite_value: {field}"
                break
        if reason is None:
            errors = sorted(VALIDATOR.iter_errors(row), key=lambda error: list(map(str, error.path)))
            if errors:
                error = errors[0]
                path = ".".join(str(part) for part in error.absolute_path) or "$"
                reason = f"contract_validation: {path}: {error.message}"
        if reason:
            rejected.append({"record": row, "reason": reason})
        else:
            valid.append(row)
    return valid, rejected
