"""Create globally distinct aircraft and paired local arrival/departure flights."""

from datetime import timedelta
import random

from airport import Airport
from config import Config
from models import AircraftState, SimulationState, utc_text


class FlightGenerator:
    def __init__(self, airport: Airport, config: Config) -> None:
        self.airport = airport
        self.config = config
        self.random = random.Random(config.random_seed)

    def generate(self, state: SimulationState) -> AircraftState:
        state.generated_count += 1
        number = state.generated_count
        prefix = f"{state.simulation_id.hex}-{number:06d}"
        airline = self.random.choice(self.airport.airlines)
        capacity = self.random.randint(100, 180)
        aircraft = {
            "aircraft_id": f"AC-{prefix}", "airline_id": airline["airline_id"],
            "registration": f"SIM-{prefix}", "model": "SIMULATED",
            "passenger_capacity": capacity,
        }
        # The first V2 route supplies provisional scheduled local milestones.
        # Resource contention can make actual milestones later.
        route = self.airport.routes[next(iter(self.airport.gates))]
        arrival_path = self.airport.path(route["arrival"][0])
        landing = next(m for m in arrival_path["phase_markers"] if m["phase"] == "LANDED")
        arrival_seconds = arrival_path["waypoints"][landing["index"]]["distance"] / self.config.movement_speed_map_units_s
        departure_path = self.airport.path(route["departure"][-1])
        takeoff = next(m for m in departure_path["phase_markers"] if m["phase"] == "TAKEOFF")
        departure_distance = sum(self.airport.end_distance(s) - self.airport.start_distance(s)
                                 for s in route["departure"][:-1])
        departure_distance += departure_path["waypoints"][takeoff["index"]]["distance"]
        departure_seconds = (self.airport.route_length(route["gate_id"], "arrival") + departure_distance) / self.config.movement_speed_map_units_s
        departure_seconds += self.config.gate_duration_s
        arrival_time = state.now + timedelta(seconds=arrival_seconds)
        departure_time = state.now + timedelta(seconds=departure_seconds)
        passenger_count = self.random.randint(0, capacity)
        arrival = {
            "flight_id": f"FL-ARR-{prefix}", "aircraft_id": aircraft["aircraft_id"],
            "flight_number": f"{airline['code']}{number:06d}A", "direction": "ARRIVAL",
            "origin_airport": "REMOTE", "destination_airport": self.airport.layout["airport_id"],
            "scheduled_departure": utc_text(arrival_time - timedelta(hours=1)),
            "scheduled_arrival": utc_text(arrival_time), "gate_id": None,
            "passenger_count": passenger_count,
        }
        departure = {
            "flight_id": f"FL-DEP-{prefix}", "aircraft_id": aircraft["aircraft_id"],
            "flight_number": f"{airline['code']}{number:06d}D", "direction": "DEPARTURE",
            "origin_airport": self.airport.layout["airport_id"], "destination_airport": "REMOTE",
            "scheduled_departure": utc_text(departure_time),
            "scheduled_arrival": utc_text(departure_time + timedelta(hours=1)),
            "gate_id": None, "passenger_count": passenger_count,
        }
        result = AircraftState(aircraft, arrival, departure)
        state.aircraft[result.aircraft_id] = result
        state.emit("AIRCRAFT_CREATED", aircraft.copy())
        state.emit("FLIGHT_CREATED", arrival.copy())
        state.emit("FLIGHT_CREATED", departure.copy())
        return result
