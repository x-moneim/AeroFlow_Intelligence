"""Run the simulation loop and publish lifecycle and tracking events to Kafka."""

from datetime import timedelta
import logging
import signal
import time

from airport import Airport
from config import Config
from flight_generator import FlightGenerator
from models import SimulationState, WeatherDecisions
from movement_engine import MovementEngine
from resource_manager import ResourceManager
from weather_decisions import WeatherPoller


class Simulation:
    def __init__(self, config: Config | None = None, state: SimulationState | None = None) -> None:
        self.config = config or Config.from_env()
        self.state = state or SimulationState()
        self.airport = Airport()
        self.resources = ResourceManager(self.airport.gates)
        self.generator = FlightGenerator(self.airport, self.config)
        self.movement = MovementEngine(self.airport, self.config, self.resources)

    def _generate_due_aircraft(self) -> None:
        state = self.state
        if state.next_generation_at > state.now:
            return

        waiting = sum(aircraft.stage == "WAITING_ARRIVAL" for aircraft in state.aircraft.values())
        interval = timedelta(seconds=self.config.generation_interval_s)
        while state.next_generation_at <= state.now:
            if waiting >= self.config.max_waiting_aircraft:
                # Check again next tick without accumulating missed generation slots.
                state.next_generation_at = state.now + timedelta(seconds=self.config.update_interval_s)
                return
            self.generator.generate(state)
            waiting += 1
            state.next_generation_at += interval

    def step(self, weather: WeatherDecisions = WeatherDecisions()) -> list[dict]:
        state = self.state
        state.events = []
        self._generate_due_aircraft()
        self.resources.begin_tick()
        # The insertion order of generated aircraft gives older flights first access.
        for aircraft in list(state.aircraft.values()):
            self.movement.step(state, aircraft, weather)
            if aircraft.stage == "COMPLETE":
                del state.aircraft[aircraft.aircraft_id]
        events = state.events
        state.events = []
        state.now += timedelta(seconds=self.config.update_interval_s)
        return events


def main() -> None:
    from event_producer import EventProducer

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    simulation = Simulation()
    producer = EventProducer.from_env()
    weather = WeatherPoller(simulation.config)
    stopping = False

    def stop(_signum, _frame) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    logging.info("simulation %s started", simulation.state.simulation_id)
    try:
        weather.start()
        while not stopping:
            started = time.monotonic()
            events = simulation.step(weather.decisions)
            producer.publish(events)
            if events:
                logging.info("tick=%s delivered=%s active_aircraft=%s", simulation.state.now.isoformat(),
                             len(events), len(simulation.state.aircraft))
            if not stopping:
                time.sleep(max(0.0, simulation.config.update_interval_s - (time.monotonic() - started)))
    except Exception:
        logging.exception("simulation stopped after an error")
        raise
    finally:
        weather.close()
        producer.close()


if __name__ == "__main__":
    main()
