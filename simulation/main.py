import logging
import os
from threading import Event


logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logging.info("%s started", os.getenv("SIMULATION_NAME", "aeroflow-simulation"))

# Placeholder service process until simulation behavior is implemented.
Event().wait()
