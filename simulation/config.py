"""Validated settings for the local, transport-independent simulation."""

from dataclasses import dataclass
from math import isfinite
import os
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Config:
    generation_interval_s: float = 30.0
    movement_speed_map_units_s: float = 80.0
    gate_duration_s: float = 90.0
    update_interval_s: float = 1.0
    random_seed: int = 1
    weather_api_url: str = "http://backend:8000/api/weather/current"
    weather_poll_interval_s: float = 10.0
    weather_request_timeout_s: float = 3.0
    max_waiting_aircraft: int = 10

    def __post_init__(self) -> None:
        if any(not isfinite(value) or value <= 0 for value in (
            self.generation_interval_s, self.movement_speed_map_units_s,
            self.gate_duration_s, self.update_interval_s)):
            raise ValueError("simulation intervals, speed and gate duration must be positive")
        if any(not isfinite(value) or value <= 0 for value in (
            self.weather_poll_interval_s, self.weather_request_timeout_s)):
            raise ValueError("weather polling interval and request timeout must be positive")
        if type(self.max_waiting_aircraft) is not int or self.max_waiting_aircraft < 1:
            raise ValueError("SIM_MAX_WAITING_AIRCRAFT must be a positive integer")
        url = urlsplit(self.weather_api_url)
        if url.scheme not in ("http", "https") or not url.hostname:
            raise ValueError("SIM_WEATHER_API_URL must be an absolute HTTP(S) URL")

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            generation_interval_s=float(os.getenv("SIM_GENERATION_INTERVAL_S", str(cls.generation_interval_s))),
            movement_speed_map_units_s=float(os.getenv("SIM_MOVEMENT_SPEED_MAP_UNITS_S", "80")),
            gate_duration_s=float(os.getenv("SIM_GATE_DURATION_S", str(cls.gate_duration_s))),
            update_interval_s=float(os.getenv("SIM_UPDATE_INTERVAL_S", "1")),
            random_seed=int(os.getenv("SIM_RANDOM_SEED", "1")),
            weather_api_url=os.getenv("SIM_WEATHER_API_URL", "http://backend:8000/api/weather/current"),
            weather_poll_interval_s=float(os.getenv("SIM_WEATHER_POLL_INTERVAL_S", "10")),
            weather_request_timeout_s=float(os.getenv("SIM_WEATHER_REQUEST_TIMEOUT_S", "3")),
            max_waiting_aircraft=int(os.getenv("SIM_MAX_WAITING_AIRCRAFT", "10")),
        )
