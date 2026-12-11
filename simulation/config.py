"""Validated settings for the local, transport-independent simulation."""

from dataclasses import dataclass
from math import isfinite
import os


@dataclass(frozen=True)
class Config:
    generation_interval_s: float = 60.0
    movement_speed_map_units_s: float = 80.0
    gate_duration_s: float = 20.0
    update_interval_s: float = 1.0
    random_seed: int = 1

    def __post_init__(self) -> None:
        if any(not isfinite(value) or value <= 0 for value in (
            self.generation_interval_s, self.movement_speed_map_units_s,
            self.gate_duration_s, self.update_interval_s)):
            raise ValueError("simulation intervals, speed and gate duration must be positive")

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            generation_interval_s=float(os.getenv("SIM_GENERATION_INTERVAL_S", "60")),
            movement_speed_map_units_s=float(os.getenv("SIM_MOVEMENT_SPEED_MAP_UNITS_S", "80")),
            gate_duration_s=float(os.getenv("SIM_GATE_DURATION_S", "20")),
            update_interval_s=float(os.getenv("SIM_UPDATE_INTERVAL_S", "1")),
            random_seed=int(os.getenv("SIM_RANDOM_SEED", "1")),
        )
