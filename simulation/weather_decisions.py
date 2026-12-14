"""Poll published operation decisions independently of the simulation tick."""

from http.client import HTTPException
import json
import logging
from threading import Event, Thread
from urllib.request import urlopen

from config import Config
from models import WeatherDecisions


LOG = logging.getLogger(__name__)


class WeatherPoller:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.decisions = WeatherDecisions()
        self._stop = Event()
        self._worker = Thread(target=self._poll, name="weather-decisions", daemon=True)

    def start(self) -> None:
        self._worker.start()

    def close(self) -> None:
        self._stop.set()

    def _poll(self) -> None:
        while not self._stop.is_set():
            try:
                self._refresh()
            except (OSError, ValueError, HTTPException) as error:
                LOG.warning("Weather decisions unavailable, retaining last known decisions: %s", error)
            self._stop.wait(self.config.weather_poll_interval_s)

    def _refresh(self) -> None:
        with urlopen(self.config.weather_api_url,
                     timeout=self.config.weather_request_timeout_s) as response:
            payload = json.load(response)
        operations = payload.get("operations") if isinstance(payload, dict) else None
        if not isinstance(operations, dict):
            raise ValueError("weather response is missing its operations object")

        known = ("ALLOWED", "ON_HOLD")
        arrivals = operations.get("arrivals")
        departures = operations.get("departures")
        previous = self.decisions
        decisions = WeatherDecisions(
            arrivals=arrivals if arrivals in known else previous.arrivals,
            departures=departures if departures in known else previous.departures,
        )
        if decisions != previous:
            self.decisions = decisions
            LOG.info("Weather decisions updated: arrivals=%s departures=%s",
                     decisions.arrivals, decisions.departures)
