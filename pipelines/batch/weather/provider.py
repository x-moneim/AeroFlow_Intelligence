"""Open-Meteo extraction and normalization into the existing weather contract."""

import json
import os
from datetime import datetime, timezone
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
    try:
        value = int(code)
    except (TypeError, ValueError):
        return None
    return next((label for codes, label in _CONDITIONS if value in codes), "OTHER")


def _timestamp(value: str) -> str:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _normalize(airport_id: str, timestamp: str, values: dict) -> dict:
    visibility = values.get("visibility")
    return {
        "airport_id": airport_id,
        "timestamp": _timestamp(timestamp),
        "temperature_c": values.get("temperature_2m"),
        "wind_speed_kmh": values.get("wind_speed_10m"),
        "wind_direction_deg": values.get("wind_direction_10m"),
        "visibility_km": visibility / 1000 if visibility is not None else None,
        "precipitation_mm": values.get("precipitation"),
        "humidity_pct": values.get("relative_humidity_2m"),
        "weather_condition": _condition(values.get("weather_code")),
    }


def fetch_observations(airport_id: str, latitude: float, longitude: float,
                       timeout_s: float = 25.0) -> tuple[list[dict], dict]:
    """Fetch current and one day of hourly history; discard future forecast hours."""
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
    with urlopen(request, timeout=timeout_s) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if "error" in payload:
        raise ValueError(f"weather provider error: {payload.get('reason', 'unknown error')}")

    now = datetime.now(timezone.utc)
    observations = {}
    current = payload.get("current") or {}
    if current.get("time"):
        item = _normalize(airport_id, current["time"], current)
        observations[item["timestamp"]] = item

    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    for index, timestamp in enumerate(times):
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        if parsed > now:
            continue
        values = {field: (hourly.get(field) or [None] * len(times))[index]
                  for field in HOURLY_FIELDS}
        item = _normalize(airport_id, timestamp, values)
        observations.setdefault(item["timestamp"], item)

    return [observations[key] for key in sorted(observations)], payload
