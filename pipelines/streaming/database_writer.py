"""Transactional PostgreSQL sink for one Spark microbatch."""

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
from psycopg2.extras import Json

from archive import archive_records, archived_rejection
from schema_validation import utc


LOG = logging.getLogger(__name__)
PIPELINE = "simulation-events-v1"
INPUT_TRIGGER_ERRORS = {
    "passenger_count exceeds aircraft capacity",
    "flight does not belong to aircraft",
    "path_distance exceeds selected path geometry",
}


class RejectedEvent(Exception):
    """A record that can be quarantined without retrying the entire batch."""


def connect():
    return psycopg2.connect(
        host=os.environ["PGHOST"], port=os.getenv("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"], connect_timeout=10,
        application_name=PIPELINE,
    )


def _run_status(cur, run_id, start, end, started, status, counts=(0, 0, 0),
                latest=None, error=None):
    cur.execute(
        """INSERT INTO monitoring.pipeline_runs AS previous
           (run_id,pipeline_name,interval_start,interval_end,started_at,finished_at,
            status,processed_count,rejected_count,duplicate_count,latest_event_at,error_message)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (run_id) DO UPDATE SET interval_start=EXCLUDED.interval_start,
             interval_end=EXCLUDED.interval_end,started_at=EXCLUDED.started_at,
             finished_at=EXCLUDED.finished_at,status=EXCLUDED.status,
             processed_count=EXCLUDED.processed_count,rejected_count=EXCLUDED.rejected_count,
             duplicate_count=EXCLUDED.duplicate_count,latest_event_at=EXCLUDED.latest_event_at,
             error_message=EXCLUDED.error_message
           WHERE previous.status <> 'SUCCEEDED'""",
        (run_id, PIPELINE, start, end, started,
         None if status == "RUNNING" else datetime.now(timezone.utc),
         status, *counts, latest, error),
    )


def _is_duplicate(cur, event, timestamp) -> bool:
    cur.execute(
        """SELECT event_id::text,simulation_id::text,sequence,schema_version,event_type,timestamp,data
           FROM staging.events WHERE event_id=%s OR (simulation_id=%s AND sequence=%s)""",
        (event["event_id"], event["simulation_id"], event["sequence"]),
    )
    existing = cur.fetchall()
    if not existing:
        return False
    expected = (event["event_id"], event["simulation_id"], event["sequence"],
                event["schema_version"], event["event_type"], timestamp, event["data"])
    if existing != [expected]:
        raise RejectedEvent("event_identity_conflict: event_id or (simulation_id, sequence) is already in use")
    return True


def _persist_event(cur, event, timestamp, high_watermarks) -> tuple[bool, int | None]:
    if _is_duplicate(cur, event, timestamp):
        return True, None

    simulation_id = event["simulation_id"]
    sequence = event["sequence"]
    if simulation_id not in high_watermarks:
        cur.execute("SELECT COALESCE(max(sequence), 0) FROM staging.events WHERE simulation_id=%s",
                    (simulation_id,))
        high_watermarks[simulation_id] = cur.fetchone()[0]
    expected = high_watermarks[simulation_id] + 1
    if sequence < expected:
        raise RejectedEvent(f"out_of_order_sequence: received {sequence}, next sequence is {expected}")

    data = event["data"]
    kind = event["event_type"]
    if kind in ("AIRCRAFT_POSITION_UPDATED", "FLIGHT_EVENT"):
        cur.execute("SELECT 1 FROM operational.flights WHERE flight_id=%s AND aircraft_id=%s",
                    (data["flight_id"], data["aircraft_id"]))
        if cur.fetchone() is None:
            raise RejectedEvent("dependency_missing: matching flight/aircraft must exist first")

    # An exact event retry was handled above. A new creation using an existing
    # entity ID or registration must fail the corresponding unique constraint.
    if kind == "AIRCRAFT_CREATED":
        cur.execute(
            """INSERT INTO operational.aircraft
               (aircraft_id,airline_id,registration,model,passenger_capacity)
               VALUES (%s,%s,%s,%s,%s)""",
            (data["aircraft_id"], data["airline_id"], data["registration"],
             data["model"], data["passenger_capacity"]),
        )
    elif kind == "FLIGHT_CREATED":
        cur.execute(
            """INSERT INTO operational.flights
               (flight_id,aircraft_id,flight_number,direction,origin_airport,
                destination_airport,scheduled_departure,scheduled_arrival,gate_id,passenger_count)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (data["flight_id"], data["aircraft_id"], data["flight_number"],
             data["direction"], data["origin_airport"], data["destination_airport"],
             utc(data["scheduled_departure"]), utc(data["scheduled_arrival"]),
             data["gate_id"], data["passenger_count"]),
        )

    cur.execute(
        """INSERT INTO staging.events
           (schema_version,simulation_id,event_id,sequence,event_type,timestamp,data)
           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (event["schema_version"], simulation_id, event["event_id"],
         sequence, kind, timestamp, Json(data)),
    )
    if kind == "AIRCRAFT_POSITION_UPDATED":
        cur.execute(
            """INSERT INTO curated.aircraft_tracking
               (event_id,simulation_id,sequence,timestamp,aircraft_id,flight_id,x,y,
                heading_deg,altitude_m,speed_kmh,flight_phase,on_ground,path_id,
                path_variant,path_distance,gate_id)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (event["event_id"], simulation_id, sequence, timestamp,
             data["aircraft_id"], data["flight_id"], data["x"], data["y"],
             data["heading_deg"], data["altitude_m"], data["speed_kmh"],
             data["flight_phase"], data["on_ground"], data["path_id"],
             data["path_variant"], data["path_distance"], data["gate_id"]),
        )
    elif kind == "FLIGHT_EVENT":
        cur.execute(
            """INSERT INTO curated.flight_events
               (event_id,simulation_id,sequence,timestamp,aircraft_id,flight_id,
                event_type,gate_id,reason,estimated_time)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (event["event_id"], simulation_id, sequence, timestamp,
             data["aircraft_id"], data["flight_id"], data["event_type"], data["gate_id"],
             data["reason"], utc(data["estimated_time"]) if data["estimated_time"] else None),
        )
    return False, expected if sequence > expected else None


def _persist_records(cur, records, quarantine_dir):
    high_watermarks = {}
    processed = duplicates = 0
    latest = None
    quarantine = []
    for raw, event, validation_error in records:
        reason = archived_rejection(quarantine_dir, raw) or validation_error
        if reason:
            quarantine.append({**raw, "reason": reason})
            continue

        timestamp = utc(event["timestamp"])
        cur.execute("SAVEPOINT simulation_event")
        try:
            duplicate, gap_start = _persist_event(cur, event, timestamp, high_watermarks)
        except RejectedEvent as exc:
            reason = str(exc)
        except psycopg2.Error as exc:
            code = exc.pgcode or ""
            message = exc.diag.message_primary
            if not (code.startswith(("22", "23"))
                    or (code == "P0001" and message in INPUT_TRIGGER_ERRORS)):
                raise
            reason = f"database_validation [{code}]: {message}"

        if reason:
            cur.execute("ROLLBACK TO SAVEPOINT simulation_event")
            quarantine.append({**raw, "reason": reason})
        cur.execute("RELEASE SAVEPOINT simulation_event")
        if reason:
            continue

        latest = max(latest, timestamp) if latest is not None else timestamp
        if duplicate:
            duplicates += 1
            continue
        processed += 1
        high_watermarks[event["simulation_id"]] = event["sequence"]
        if gap_start is not None:
            LOG.warning("sequence gap simulation_id=%s missing=%s..%s topic=%s partition=%s offset=%s",
                        event["simulation_id"], gap_start, event["sequence"] - 1,
                        raw["topic"], raw["partition"], raw["offset"])

    # Durable rejections are reused if this transaction fails or its outcome is unknown.
    archive_records(quarantine_dir, quarantine)
    return (processed, len(quarantine), duplicates), latest


def write_batch(records, quarantine_dir: Path) -> tuple[int, int, int]:
    """Commit accepted events and their successful monitoring counts together."""
    offsets = [(raw["topic"], raw["partition"], raw["offset"]) for raw, _, _ in records]
    run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{PIPELINE}:offsets:{json.dumps(offsets)}"))
    started = datetime.now(timezone.utc)
    times = [utc(event["timestamp"]) for _, event, _ in records if event is not None]
    start = min(times, default=started)
    end = max(times, default=started)
    conn = connect()
    try:
        with conn, conn.cursor() as cur:
            # Hold a session lock across monitoring, archives and the sink transaction.
            cur.execute("SELECT pg_advisory_lock(hashtext(%s), 0)", (PIPELINE,))
            cur.execute(
                """SELECT processed_count,rejected_count,duplicate_count
                   FROM monitoring.pipeline_runs WHERE run_id=%s AND status='SUCCEEDED'""",
                (run_id,),
            )
            previous = cur.fetchone()
            if previous is not None:
                archived_count = sum(archived_rejection(quarantine_dir, raw) is not None
                                     for raw, _, _ in records)
                if archived_count != previous[1]:
                    raise RuntimeError(f"Quarantine archive count does not match completed streaming run {run_id}")
                return previous
            _run_status(cur, run_id, start, end, started, "RUNNING")

        try:
            with conn, conn.cursor() as cur:
                cur.execute("SET LOCAL synchronous_commit = on")
                counts, latest = _persist_records(cur, records, quarantine_dir)
                _run_status(cur, run_id, start, end, started, "SUCCEEDED", counts, latest)
        except Exception as exc:
            try:
                with conn, conn.cursor() as cur:
                    _run_status(cur, run_id, start, end, started, "FAILED", error=str(exc)[:2000])
            except psycopg2.Error:
                LOG.exception("could not record failed streaming run_id=%s", run_id)
            raise
        return counts
    finally:
        conn.close()
