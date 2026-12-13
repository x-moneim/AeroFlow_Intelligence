"""Focused unit checks for the weather batch normalizer and quality gate."""

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch


WEATHER_DIR = Path(__file__).resolve().parents[1] / "pipelines" / "batch" / "weather"
sys.path.insert(0, str(WEATHER_DIR))

import provider
from transform import validate_observations


class ProviderTests(unittest.TestCase):
    def test_current_and_hourly_values_normalize_and_deduplicate(self):
        hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
        stamp = hour.strftime("%Y-%m-%dT%H:%M")
        previous = (hour - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        payload = {
            "current": {"time": stamp, "temperature_2m": 19.0, "relative_humidity_2m": 50,
                        "precipitation": 0.0, "weather_code": 0, "wind_speed_10m": 12.0,
                        "wind_direction_10m": 270, "visibility": 10000},
            "hourly": {"time": [previous, stamp], "temperature_2m": [17.0, 18.0],
                       "relative_humidity_2m": [60, 55], "precipitation": [0.1, 0.0],
                       "weather_code": [3, 1], "wind_speed_10m": [8.0, 10.0],
                       "wind_direction_10m": [180, 250], "visibility": [5000, 9000]},
        }

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps(payload).encode("utf-8")

        with patch.object(provider, "urlopen", return_value=Response()):
            rows, raw = provider.fetch_observations("APT01", 35.594444, -5.32)

        self.assertEqual(raw, payload)
        self.assertEqual(len(rows), 2)
        latest = rows[-1]
        self.assertEqual(latest["temperature_c"], 19.0)  # current replaces same-hour value
        self.assertEqual(latest["visibility_km"], 10.0)
        self.assertEqual(latest["weather_condition"], "CLEAR")
        self.assertEqual(latest["timestamp"], f"{stamp}:00Z")


class WeatherQualityTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "airport_id": "APT01", "timestamp": "2026-12-12T00:00:00Z",
            "temperature_c": 20.0, "wind_speed_kmh": None, "wind_direction_deg": None,
            "visibility_km": 10.0, "precipitation_mm": 0.0, "humidity_pct": 55,
            "weather_condition": "CLEAR",
        }

    def test_schema_nullability_and_invalid_range(self):
        accepted, rejected = validate_observations([
            self.valid, dict(self.valid, wind_direction_deg=360),
        ])
        self.assertEqual(len(accepted), 1)
        self.assertIsNone(accepted[0]["wind_speed_kmh"])
        self.assertEqual(len(rejected), 1)
        self.assertIn("contract_validation", rejected[0]["reason"])

    def test_non_finite_numbers_are_quarantined(self):
        accepted, rejected = validate_observations([dict(self.valid, temperature_c=float("nan"))])
        self.assertEqual(accepted, [])
        self.assertEqual(rejected[0]["reason"], "non_finite_value: temperature_c")


if __name__ == "__main__":
    unittest.main()
