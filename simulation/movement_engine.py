"""Advance aircraft over V2 route segments and emit lifecycle/tracking events."""

from bisect import bisect_right
from datetime import datetime

from airport import Airport
from config import Config
from models import AircraftState, SimulationState, WeatherDecisions
from resource_manager import ResourceManager


DELAY_THRESHOLD_S = 15 * 60


class MovementEngine:
    def __init__(self, airport: Airport, config: Config, resources: ResourceManager) -> None:
        self.airport = airport
        self.config = config
        self.resources = resources

    def _segments(self, aircraft: AircraftState) -> list[dict]:
        direction = "departure" if aircraft.stage in ("DEPARTING", "COMPLETE") else "arrival"
        return self.airport.routes[aircraft.gate_id][direction]

    def _delayed(self, state: SimulationState, aircraft: AircraftState, departure: bool,
                 enforcement_enabled: bool) -> None:
        flight = aircraft.departure_flight if departure else aircraft.arrival_flight
        field = "scheduled_departure" if departure else "scheduled_arrival"
        scheduled = datetime.fromisoformat(flight[field].replace("Z", "+00:00"))
        delay_s = (state.now - scheduled).total_seconds()
        if delay_s >= DELAY_THRESHOLD_S:
            hold_s = aircraft.departure_weather_hold_s if departure else aircraft.arrival_weather_hold_s
            # Attribute a delay to weather when confirmed hold time pushed it past the threshold.
            reason = "WEATHER" if enforcement_enabled and delay_s - hold_s < DELAY_THRESHOLD_S else "OTHER"
            state.lifecycle(aircraft, "FLIGHT_DELAYED", departure=departure,
                            gate_id=aircraft.gate_id, reason=reason)

    def _tracking(self, state: SimulationState, aircraft: AircraftState, moving: bool) -> None:
        segment = self._segments(aircraft)[aircraft.segment_index]
        state.emit("AIRCRAFT_POSITION_UPDATED", {
            "aircraft_id": aircraft.aircraft_id, "flight_id": aircraft.flight["flight_id"],
            "x": round(aircraft.x, 3), "y": round(aircraft.y, 3),
            "heading_deg": round(aircraft.heading_deg % 360, 3),
            "altitude_m": 0.0 if aircraft.on_ground else 300.0,
            "speed_kmh": (30.0 if aircraft.on_ground else 220.0) if moving else 0.0,
            "flight_phase": aircraft.phase, "on_ground": aircraft.on_ground,
            "path_id": segment["path_id"], "path_variant": segment["variant"],
            "path_distance": round(aircraft.path_distance, 3), "gate_id": aircraft.gate_id,
        })

    def _enter(self, state: SimulationState, aircraft: AircraftState, decision: str) -> bool:
        gate_id = aircraft.gate_id or self.resources.available_gate()
        if gate_id is None:
            return False
        segment = self.airport.routes[gate_id]["arrival"][0]
        resources = self.airport.movement_blocks(segment, segment["from_index"])
        if decision != "ALLOWED":
            if decision == "ON_HOLD" and self.resources.can_transfer(aircraft.aircraft_id, resources):
                aircraft.arrival_weather_hold_s += self.config.update_interval_s
            return False

        if not self.resources.transfer(aircraft.aircraft_id, resources):
            return False
        if aircraft.gate_id is None:
            aircraft.gate_id = self.resources.reserve_gate(aircraft.aircraft_id)
            state.lifecycle(aircraft, "GATE_RESERVED", gate_id=gate_id)
        aircraft.stage = "ARRIVING"
        aircraft.path_distance = self.airport.start_distance(segment)
        aircraft.x, aircraft.y, aircraft.heading_deg = self.airport.position(segment, aircraft.path_distance)
        state.lifecycle(aircraft, "RADAR_ENTERED", gate_id=aircraft.gate_id)
        return True

    def _advance(self, state: SimulationState, aircraft: AircraftState, enforcement_enabled: bool) -> bool:
        segments = self._segments(aircraft)
        segment = segments[aircraft.segment_index]
        end = self.airport.end_distance(segment)
        if aircraft.path_distance >= end - 1e-6:
            if aircraft.segment_index == len(segments) - 1:
                if aircraft.stage == "ARRIVING":
                    self.resources.release_movement(aircraft.aircraft_id)
                    self.resources.occupy_gate(aircraft.gate_id, aircraft.aircraft_id)
                    aircraft.stage = "AT_GATE"
                    aircraft.phase = "AT_GATE"
                    aircraft.heading_deg = self.airport.gates[aircraft.gate_id]["arrival_heading_deg"]
                    aircraft.gate_arrival_at = state.now
                    state.lifecycle(aircraft, "GATE_OCCUPIED", gate_id=aircraft.gate_id)
                else:
                    aircraft.phase = "EXITED"
                    state.lifecycle(aircraft, "RADAR_EXITED", departure=True, gate_id=aircraft.gate_id)
                    self.resources.release_movement(aircraft.aircraft_id)
                    aircraft.stage = "COMPLETE"
                return False
            following = segments[aircraft.segment_index + 1]
            blocks = self.airport.movement_blocks(following, following["from_index"])
            if not self.resources.transfer(aircraft.aircraft_id, blocks):
                return False
            aircraft.segment_index += 1
            aircraft.path_distance = self.airport.start_distance(following)
            segment = following
            end = self.airport.end_distance(segment)
            aircraft.phase = "TAXI_TO_GATE" if aircraft.stage == "ARRIVING" else "TAXI_TO_RUNWAY"
        old_distance = aircraft.path_distance
        target = min(end, old_distance + self.config.movement_speed_map_units_s * self.config.update_interval_s)
        distances = self.airport.distances(segment)
        # Check every traversed edge, even if one tick can cross several blocks.
        first_edge = bisect_right(distances, old_distance) - 1
        for edge in range(first_edge, segment["to_index"]):
            blocks = self.airport.movement_blocks(segment, edge)
            if not self.resources.transfer(aircraft.aircraft_id, blocks):
                break
            aircraft.path_distance = min(target, distances[edge + 1])
            if aircraft.path_distance == target:
                break
        aircraft.x, aircraft.y, aircraft.heading_deg = self.airport.position(segment, aircraft.path_distance)
        for marker in self.airport.path(segment).get("phase_markers", []):
            marker_distance = self.airport.path(segment)["waypoints"][marker["index"]]["distance"]
            if old_distance < marker_distance <= aircraft.path_distance:
                departure = marker["phase"] == "TAKEOFF"
                self._delayed(state, aircraft, departure, enforcement_enabled)
                aircraft.phase = marker["phase"]
                aircraft.on_ground = marker["on_ground"]
                state.lifecycle(aircraft, marker["phase"], departure=departure, gate_id=aircraft.gate_id)
        if aircraft.stage == "DEPARTING" and segment["variant"] == "departure" and aircraft.path_distance >= end - 1e-6:
            self.resources.release_gate(aircraft.gate_id, aircraft.aircraft_id)
            state.lifecycle(aircraft, "GATE_RELEASED", departure=True, gate_id=aircraft.gate_id)
        if aircraft.stage == "DEPARTING" and segment["path_id"] == "P02" and aircraft.phase == "TAKEOFF":
            path = self.airport.path(segment)
            marker = next(m for m in path["phase_markers"] if m["phase"] == "TAKEOFF")
            marker_distance = path["waypoints"][marker["index"]]["distance"]
            if old_distance >= marker_distance:
                aircraft.phase = "DEPARTING"
        return aircraft.path_distance > old_distance

    def step(self, state: SimulationState, aircraft: AircraftState, weather: WeatherDecisions) -> None:
        if aircraft.stage == "WAITING_ARRIVAL":
            decision = weather.arrivals if weather.enforcement_enabled else "ALLOWED"
            if self._enter(state, aircraft, decision):
                self._tracking(state, aircraft, False)
            return
        if aircraft.stage == "AT_GATE":
            elapsed = (state.now - aircraft.gate_arrival_at).total_seconds()
            if not aircraft.boarding_started and elapsed >= self.config.gate_duration_s / 2:
                aircraft.boarding_started = True
                aircraft.phase = "BOARDING"
                state.lifecycle(aircraft, "BOARDING_STARTED", gate_id=aircraft.gate_id)
            if elapsed >= self.config.gate_duration_s:
                segment = self.airport.routes[aircraft.gate_id]["departure"][0]
                resources = self.airport.movement_blocks(segment, segment["from_index"])
                if weather.enforcement_enabled and weather.departures != "ALLOWED":
                    if (weather.departures == "ON_HOLD"
                            and self.resources.can_transfer(aircraft.aircraft_id, resources)):
                        aircraft.departure_weather_hold_s += self.config.update_interval_s
                elif self.resources.transfer(aircraft.aircraft_id, resources):
                    aircraft.stage = "DEPARTING"
                    aircraft.segment_index = 0
                    aircraft.path_distance = self.airport.start_distance(segment)
                    aircraft.phase = "TAXI_TO_RUNWAY"
                    aircraft.heading_deg = (aircraft.heading_deg + 180) % 360
                    self._tracking(state, aircraft, False)
                    return
            self._tracking(state, aircraft, False)
            return
        moving = self._advance(state, aircraft, weather.enforcement_enabled)
        self._tracking(state, aircraft, moving)
