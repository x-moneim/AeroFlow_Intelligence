"""One-shot weather batch: source API -> quality checks -> PostgreSQL publish."""

import argparse
import json
import logging
import os
import sys
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.parse import quote

from provider import ATTRIBUTION, fetch_response, normalize_response
from sink import begin_run, connect, finish_run, lock_ingestion, needs_bootstrap
from transform import validate_observations


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
LOG = logging.getLogger("aeroflow.weather_batch")


def _atomic_write(target: Path, contents: bytes) -> None:
    temp = target.with_suffix(".tmp")
    with temp.open("wb") as stream:
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, target)
    directory_fd = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def airports() -> list[dict]:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT airport_id,weather_latitude,weather_longitude FROM operational.airport ORDER BY airport_id")
            return [{"airport_id": row[0], "latitude": float(row[1]), "longitude": float(row[2])}
                    for row in cur.fetchall()]
    finally:
        conn.close()


def weather_max_age() -> int:
    max_age = int(os.getenv("WEATHER_MAX_AGE_MINUTES", "60"))
    if max_age < 1:
        raise ValueError("WEATHER_MAX_AGE_MINUTES must be positive")
    return max_age


def ingest(*, bootstrap: bool) -> int:
    run_id = uuid.uuid4()
    started = datetime.now(timezone.utc)
    start_arg = None if bootstrap else os.getenv("BATCH_INTERVAL_START")
    end_arg = None if bootstrap else os.getenv("BATCH_INTERVAL_END")
    run_started = False
    accepted, rejected = [], []
    latest = None
    try:
        if start_arg is None and end_arg is None:
            interval = (started, started)
        else:
            if not start_arg or not end_arg:
                raise ValueError("both weather interval bounds are required")
            interval = tuple(datetime.fromisoformat(value.replace("Z", "+00:00"))
                             for value in (start_arg, end_arg))
            if any(value.utcoffset() is None for value in interval) or interval[0] > interval[1]:
                raise ValueError("weather interval must be ordered and include time zone offsets")
        begin_run(run_id, started, interval)
        run_started = True
        raw_dir = Path(os.getenv("WEATHER_RAW_DIR", "/storage/raw/weather"))
        quarantine_dir = Path(os.getenv("WEATHER_QUARANTINE_DIR", "/storage/quarantine/weather"))
        raw_dir.mkdir(parents=True, exist_ok=True)
        quarantine_dir.mkdir(parents=True, exist_ok=True)
        max_age = weather_max_age()

        for airport in airports():
            airport_id = airport["airport_id"]
            try:
                status, body = fetch_response(airport["latitude"], airport["longitude"])
            except (OSError, HTTPException) as error:
                rejected.append({"airport_id": airport_id, "record": None,
                                 "reason": f"provider_request_failed: {error}"})
                continue

            fetched_at = datetime.now(timezone.utc)
            archive = f"open-meteo-{run_id}-{quote(airport_id, safe='')}.json"
            _atomic_write(raw_dir / archive, body)
            cutoff = min(fetched_at, interval[1]) if end_arg else fetched_at
            rows, source_rejections = normalize_response(airport_id, status, body, cutoff, fetched_at)
            valid, contract_rejections = validate_observations(rows)
            airport_rejections = source_rejections + contract_rejections

            observations = {}
            for row in valid:
                timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                observations.setdefault(timestamp, row)
            if observations:
                latest_at_airport = max(observations)
                latest = max(latest, latest_at_airport) if latest else latest_at_airport
                if cutoff - latest_at_airport > timedelta(minutes=max_age):
                    reason = f"stale_response: latest observation exceeds {max_age} minutes at cutoff"
                    airport_rejections.extend({"record": row, "reason": reason} for row in valid)
                else:
                    accepted.extend(observations[stamp] for stamp in sorted(observations))
            elif not airport_rejections:
                airport_rejections.append({"record": None, "reason": "no_observations_at_cutoff"})

            rejected.extend(dict(row, airport_id=airport_id, raw_archive=archive)
                            for row in airport_rejections)
        if rejected:
            contents = json.dumps(rejected, ensure_ascii=True, allow_nan=False) + "\n"
            _atomic_write(quarantine_dir / f"weather-{run_id}.json", contents.encode("utf-8"))
        if not accepted:
            raise RuntimeError("weather batch found no fresh, contract-valid observations")
        finish_run(run_id, started, interval, accepted, len(rejected))
        LOG.info("weather batch committed run_id=%s accepted=%d rejected=%d attribution=%s",
                 run_id, len(accepted), len(rejected), ATTRIBUTION)
        return 0
    except Exception as exc:
        LOG.exception("weather batch failed run_id=%s", run_id)
        if run_started:
            try:
                finish_run(run_id, started, interval, [], len(rejected), latest=latest, error=str(exc))
            except Exception:
                LOG.exception("could not persist weather batch failure run_id=%s", run_id)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", action="store_true", help="ingest only when weather is missing or stale")
    args = parser.parse_args()

    try:
        with closing(connect()) as lock_connection:
            if not lock_ingestion(lock_connection, wait=not args.bootstrap):
                LOG.info("Weather bootstrap skipped because ingestion is already running")
                return 0
            if args.bootstrap and not needs_bootstrap(lock_connection, weather_max_age()):
                LOG.info("Weather bootstrap skipped because observations are fresh")
                return 0
            return ingest(bootstrap=args.bootstrap)
    except Exception:
        LOG.exception("Could not prepare weather ingestion")
        return 1


if __name__ == "__main__":
    sys.exit(main())
