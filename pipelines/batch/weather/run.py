"""One-shot weather batch: source API -> quality checks -> PostgreSQL publish."""

import json
import logging
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from provider import ATTRIBUTION, fetch_observations
from sink import begin_run, finish_run, connect
from transform import validate_observations


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
LOG = logging.getLogger("aeroflow.weather_batch")
ROOT = next(parent for parent in Path(__file__).resolve().parents if
            (parent / "contracts" / "data" / "entities.schema.json").is_file())


def _atomic_json(target: Path, payload) -> None:
    temp = target.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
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


def main() -> int:
    run_id = uuid.uuid4()
    started = datetime.now(timezone.utc)
    begin_run(run_id, started)
    raw_dir = Path(os.getenv("WEATHER_RAW_DIR", "/storage/raw/weather"))
    quarantine_dir = Path(os.getenv("WEATHER_QUARANTINE_DIR", "/storage/quarantine/weather"))
    raw_dir.mkdir(parents=True, exist_ok=True)
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    rejected_count = 0
    try:
        raw_payloads, candidates = [], []
        for airport in airports():
            rows, payload = fetch_observations(airport["airport_id"], airport["latitude"],
                                               airport["longitude"])
            raw_payloads.append({"provider": ATTRIBUTION, "airport_id": airport["airport_id"],
                                 "fetched_at": datetime.now(timezone.utc).isoformat(), "payload": payload})
            candidates.extend(rows)
        accepted, rejected = validate_observations(candidates)
        rejected_count = len(rejected)

        # A stale or future sample must not silently become the dashboard's latest weather.
        now = datetime.now(timezone.utc)
        max_age = int(os.getenv("WEATHER_MAX_AGE_MINUTES", "60"))
        latest_by_airport = {}
        for row in accepted:
            stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            latest_by_airport[row["airport_id"]] = max(stamp, latest_by_airport.get(row["airport_id"], stamp))
        if not latest_by_airport:
            raise RuntimeError("weather provider returned no contract-valid observations")
        stale = {airport_id: stamp.isoformat() for airport_id, stamp in latest_by_airport.items()
                 if stamp > now or (now - stamp).total_seconds() > max_age * 60}
        if stale:
            raise RuntimeError(f"stale weather response; latest observations exceed {max_age} minutes: {stale}")

        # Archive source and rejected rows durably before the PostgreSQL transaction.
        _atomic_json(raw_dir / f"open-meteo-{run_id}.json", raw_payloads)
        if rejected:
            _atomic_json(quarantine_dir / f"weather-{run_id}.json", rejected)
        finish_run(run_id, started, accepted, rejected_count)
        LOG.info("weather batch committed run_id=%s extracted=%d accepted=%d rejected=%d latest=%s attribution=%s",
                 run_id, len(candidates), len(accepted), len(rejected),
                 max(latest_by_airport.values()).isoformat(), ATTRIBUTION)
        return 0
    except Exception as exc:
        LOG.exception("weather batch failed run_id=%s", run_id)
        try:
            finish_run(run_id, started, [], rejected_count, str(exc))
        except Exception:
            LOG.exception("could not persist weather batch failure run_id=%s", run_id)
        return 1


if __name__ == "__main__":
    sys.exit(main())
