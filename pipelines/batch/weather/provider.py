"""Open-Meteo extraction and normalization into the existing weather contract."""

import json
import math
import os
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_URL = os.getenv("WEATHER_API_URL", "https://api.open-meteo.com/v1/forecast")
ATTRIBUTION = "Weather data: Open-Meteo.com, CC BY 4.0"
HOURLY_FIELDS = (
    "temperature_2m", "relative_humidity_2m", "precipitation", "weather_code",
    "wind_speed_10m", "wind_direction_10m", "visibility",
)
CURRENT_FIELDS = HOURLY_FIELDS

_CONDITIONS = (
    (frozenset({0}), "CLEAR"),
    (frozenset({1, 2, 3}), "CLOUDY"),
    (frozenset({45, 48}), "FOG"),
    (frozenset({51, 53, 55, 56, 57}), "DRIZZLE"),
    (frozenset({61, 63, 65, 66, 67}), "RAIN"),
    (frozenset({71, 73, 75, 77}), "SNOW"),
    (frozenset({80, 81, 82}), "RAIN_SHOWERS"),
    (frozenset({85, 86}), "SNOW_SHOWERS"),
    (frozenset({95, 96, 99}), "THUNDERSTORM"),
)


def _condition(code):
    if code is None:
        return None
    if type(code) is not int and not (isinstance(code, float) and code.is_integer()):
        raise ValueError("weather_code must be an integer")
    return next((label for codes, label in _CONDITIONS if code in codes), "OTHER")


def _timestamp(value) -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("time must be an ISO 8601 date and time")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _normalize(airport_id: str, timestamp: datetime, values: dict) -> dict:
    visibility = values.get("visibility")
    return {
        "airport_id": airport_id,
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "temperature_c": values.get("temperature_2m"),
        "wind_speed_kmh": values.get("wind_speed_10m"),
        "wind_direction_deg": values.get("wind_direction_10m"),
        "visibility_km": visibility / 1000 if type(visibility) in (int, float) else visibility,
        "precipitation_mm": values.get("precipitation"),
        "humidity_pct": values.get("relative_humidity_2m"),
        "weather_condition": _condition(values.get("weather_code")),
    }


def fetch_response(latitude: float, longitude: float, timeout_s: float = 25.0) -> tuple[int, bytes]:
    """Return the HTTP status and original response body, including HTTP errors."""
    params = urlencode({
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join(CURRENT_FIELDS),
        "hourly": ",".join(HOURLY_FIELDS),
        "past_days": 1,
        "forecast_days": 1,
        "timezone": "UTC",
        "wind_speed_unit": "kmh",
    })
    request = Request(f"{API_URL}?{params}", headers={"User-Agent": "AeroFlow_Intelligence/1.0"})
    try:
        with urlopen(request, timeout=timeout_s) as response:
            return response.status, response.read()
    except HTTPError as error:
        with error:
            return error.code, error.read()


def _finite_number(value: str):
    number = float(value)
    return number if math.isfinite(number) else value


def normalize_response(airport_id: str, status: int, body: bytes, cutoff: datetime,
                       fetched_at: datetime) -> tuple[list[dict], list[dict]]:
    """Normalize individual observations once the response is safely archived."""
    rows, rejected = [], []

    def reject(record, reason):
        rejected.append({"record": record, "reason": reason})

    if not 200 <= status < 300:
        reject(None, f"provider_http_error: {status}")
        return rows, rejected
    try:
        payload = json.loads(body, parse_float=_finite_number, parse_constant=str)
    except ValueError as error:
        reject(None, f"invalid_provider_json: {error}")
        return rows, rejected
    if not isinstance(payload, dict):
        reject(payload, "invalid_provider_response: expected an object")
        return rows, rejected
    if payload.get("error"):
        reject(None, f"provider_error: {payload.get('reason', 'unknown error')}")
        return rows, rejected

    # Preserve current-first precedence when it passes validation.
    current = payload.get("current")
    if current is not None:
        try:
            if not isinstance(current, dict):
                raise ValueError("current must be an object")
            timestamp = _timestamp(current.get("time"))
            if timestamp > fetched_at:
                reject(current, "future_observation: current time is after fetch time")
            elif timestamp <= cutoff:
                rows.append(_normalize(airport_id, timestamp, current))
        except (ValueError, OverflowError) as error:
            reject(current, f"invalid_current_observation: {error}")

    hourly = payload.get("hourly")
    if hourly is None:
        return rows, rejected
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
        reject(hourly, "invalid_hourly_response: expected an object with a time array")
        return rows, rejected
    for index, value in enumerate(hourly["time"]):
        record = {"time": value, "hourly_index": index}
        try:
            timestamp = _timestamp(value)
            if timestamp > cutoff:
                continue  # The forecast endpoint also returns hours after the cutoff.
            for field in HOURLY_FIELDS:
                values = hourly.get(field)
                if values is not None and (not isinstance(values, list) or index >= len(values)):
                    raise ValueError(f"{field} has no value at hourly index {index}")
                record[field] = values[index] if values is not None else None
            rows.append(_normalize(airport_id, timestamp, record))
        except (ValueError, OverflowError) as error:
            reject(record, f"invalid_hourly_observation: {error}")
    return rows, rejected
