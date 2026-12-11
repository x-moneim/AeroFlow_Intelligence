import os
from math import isfinite
from zoneinfo import ZoneInfo

PGHOST = os.getenv("PGHOST", "postgres")
PGPORT = os.getenv("PGPORT", "5432")
PGDATABASE = os.getenv("PGDATABASE", "aeroflow")
PGUSER = os.getenv("PGUSER", "aeroflow_api")
PGPASSWORD = os.getenv("PGPASSWORD", "")

if PGUSER != "aeroflow_api":
    raise ValueError("PGUSER must be aeroflow_api")

# The airport layout mart does not publish the timezone from operational.airport.
AIRPORT_TIMEZONE = ZoneInfo(os.getenv("AIRPORT_TIMEZONE", "Africa/Casablanca")).key
WEATHER_MAX_AGE_MINUTES = int(os.getenv("WEATHER_MAX_AGE_MINUTES", "60"))
WS_LIVE_INTERVAL_SECONDS = float(os.getenv("WS_LIVE_INTERVAL_SECONDS", "1"))
STATISTICS_PIPELINE_NAME = os.getenv("STATISTICS_PIPELINE_NAME", "statistics")

if WEATHER_MAX_AGE_MINUTES < 1:
    raise ValueError("WEATHER_MAX_AGE_MINUTES must be positive")
if not isfinite(WS_LIVE_INTERVAL_SECONDS) or WS_LIVE_INTERVAL_SECONDS <= 0:
    raise ValueError("WS_LIVE_INTERVAL_SECONDS must be finite and positive")
