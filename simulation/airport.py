"""Read the original V2 airport references without altering their geometry."""

from bisect import bisect_right
import json
from math import atan2, degrees
from pathlib import Path

from movement_blocks import build_movement_blocks


LOCAL_SEED = Path(__file__).resolve().parents[1] / "database" / "seed"
SEED = LOCAL_SEED if LOCAL_SEED.is_dir() else Path("/seed")


class Airport:
    def __init__(self, seed_dir: Path = SEED) -> None:
        self.layout = json.loads((seed_dir / "airport_layout.json").read_text())
        self.paths_data = json.loads((seed_dir / "paths.json").read_text())
        self.airlines = json.loads((seed_dir / "airlines.json").read_text())
        self.paths = {(p["path_id"], p["variant"]): p for p in self.paths_data["paths"]}
        self.gates = {g["gate_id"]: g for g in self.layout["gates"]}
        self.routes = {r["gate_id"]: r for r in self.layout["route_templates"]}
        if self.layout["coordinate_system"]["type"] != "LOCAL_XY" or self.paths_data["coordinate_system"] != "LOCAL_XY":
            raise ValueError("expected V2 LOCAL_XY references")
        if set(self.gates) != set(self.routes):
            raise ValueError("every gate needs one route template")
        for route in self.routes.values():
            for direction in ("arrival", "departure"):
                previous = None
                for segment in route[direction]:
                    path = self.path(segment)
                    start = path["waypoints"][segment["from_index"]]
                    end = path["waypoints"][segment["to_index"]]
                    if previous and (abs(previous["x"] - start["x"]) > .01 or abs(previous["y"] - start["y"]) > .01):
                        raise ValueError("route segments do not meet")
                    previous = end
        self._blocks = build_movement_blocks(self.paths, self.gates, self.routes)
        self._distances = {key: tuple(p["distance"] for p in path["waypoints"])
                           for key, path in self.paths.items()}

    def path(self, segment: dict) -> dict:
        return self.paths[(segment["path_id"], segment["variant"])]

    def distances(self, segment: dict) -> tuple[float, ...]:
        return self._distances[segment["path_id"], segment["variant"]]

    def movement_blocks(self, segment: dict, edge_index: int) -> tuple[str, ...]:
        return self._blocks[segment["path_id"], segment["variant"]][edge_index]

    def start_distance(self, segment: dict) -> float:
        return self.path(segment)["waypoints"][segment["from_index"]]["distance"]

    def end_distance(self, segment: dict) -> float:
        return self.path(segment)["waypoints"][segment["to_index"]]["distance"]

    def position(self, segment: dict, distance: float) -> tuple[float, float, float]:
        points = self.path(segment)["waypoints"]
        distance = min(max(distance, self.start_distance(segment)), self.end_distance(segment))
        index = min(max(bisect_right(self.distances(segment), distance) - 1, 0), len(points) - 2)
        first, second = points[index], points[index + 1]
        span = second["distance"] - first["distance"]
        fraction = (distance - first["distance"]) / span if span else 0.0
        x = first["x"] + fraction * (second["x"] - first["x"])
        y = first["y"] + fraction * (second["y"] - first["y"])
        heading = degrees(atan2(second["x"] - first["x"], first["y"] - second["y"])) % 360
        return x, y, heading

    def route_length(self, gate_id: str, direction: str) -> float:
        return sum(self.end_distance(s) - self.start_distance(s) for s in self.routes[gate_id][direction])
