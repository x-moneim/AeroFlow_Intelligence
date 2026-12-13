"""Transactional PostgreSQL sink for one Spark microbatch."""

import json
import logging
import os
import uuid
from datetime import datetime, timezone

import psycopg2
from psycopg2.extras import Json


LOG = logging.getLogger(__name__)
PIPELINE = "simulation-events-v1"


def connect():
    return psycopg2.connect(
        host=os.environ["PGHOST"], port=os.getenv("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"], connect_timeout=10,
        application_name=PIPELINE,
    )


def _utc(value: str):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _run_status(conn, run_id, start, end, started, status, processed, rejected,
                duplicates, latest=None, error=None, finish=True):
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO monitoring.pipeline_runs
               (run_id,pipeline_name,interval_start,interval_end,started_at,finished_at,
                status,processed_count,rejected_count,duplicate_count,latest_event_at,error_message)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (run_id) DO UPDATE SET finished_at=EXCLUDED.finished_at,
                 status=EXCLUDED.status,processed_count=EXCLUDED.processed_count,
                 rejected_count=EXCLUDED.rejected_count,duplicate_count=EXCLUDED.duplicate_count,
                 latest_event_at=EXCLUDED.latest_event_at,error_message=EXCLUDED.error_message""",
            (str(run_id), PIPELINE, start, end, started,
             datetime.now(timezone.utc) if finish else None, status,
             processed, rejected, duplicates, latest, error),
        )


def write_batch(events: list[dict], batch_id: int, schema_rejected: int = 0) -> dict:
    """Write all accepted records atomically; replay is safe by event and sequence keys."""
    now = datetime.now(timezone.utc)
    ordered = sorted(events, key=lambda e: (e["simulation_id"], e["sequence"]))
    times = [_utc(e["timestamp"]) for e in ordered]
    start = min(times, default=now)
    end = max(times, default=now)
    latest = end if times else None
    run_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{PIPELINE}:{batch_id}")
    conn = connect()
    try:
        with conn:
            _run_status(conn, run_id, start, end, now, "RUNNING", 0, 0, 0,
                        finish=False)
        processed = duplicates = 0
        rejected = schema_rejected
        try:
            with conn:
                with conn.cursor() as cur:
                    for event in ordered:
                        cur.execute(
                            """SELECT event_id,simulation_id,sequence,event_type,timestamp,data
                               FROM staging.events WHERE event_id=%s OR (simulation_id=%s AND sequence=%s)""",
                            (event["event_id"], event["simulation_id"], event["sequence"]),
                        )
                        existing = cur.fetchone()
                        if existing:
                            same_event = (
                                str(existing[0]) == event["event_id"]
                                and str(existing[1]) == event["simulation_id"]
                                and existing[2] == event["sequence"]
                                and existing[3] == event["event_type"]
                                and existing[4] == _utc(event["timestamp"])
                                and existing[5] == event["data"]
                            )
                            if same_event:
                                duplicates += 1
                                continue
                            rejected += 1
                            event["_rejection_reason"] = "event_id or (simulation_id, sequence) conflicts with a different stored event"
                            continue
                        data = event["data"]
                        kind = event["event_type"]
                        if kind in ("AIRCRAFT_POSITION_UPDATED", "FLIGHT_EVENT"):
                            cur.execute("SELECT 1 FROM operational.flights WHERE flight_id=%s AND aircraft_id=%s",
                                        (data["flight_id"], data["aircraft_id"]))
                            if cur.fetchone() is None:
                                rejected += 1
                                event["_rejection_reason"] = "dependency_missing: matching flight/aircraft must exist first"
                                continue
                        if kind == "AIRCRAFT_CREATED":
                            cur.execute(
                                """INSERT INTO operational.aircraft
                                   (aircraft_id,airline_id,registration,model,passenger_capacity)
                                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT (aircraft_id) DO NOTHING""",
                                (data["aircraft_id"], data["airline_id"], data["registration"],
                                 data["model"], data["passenger_capacity"]),
                            )
                        elif kind == "FLIGHT_CREATED":
                            cur.execute(
                                """INSERT INTO operational.flights
                                   (flight_id,aircraft_id,flight_number,direction,origin_airport,
                                    destination_airport,scheduled_departure,scheduled_arrival,gate_id,passenger_count)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                                   ON CONFLICT (flight_id) DO NOTHING""",
                                (data["flight_id"], data["aircraft_id"], data["flight_number"],
                                 data["direction"], data["origin_airport"], data["destination_airport"],
                                 _utc(data["scheduled_departure"]), _utc(data["scheduled_arrival"]),
                                 data["gate_id"], data["passenger_count"]),
                            )
                        cur.execute(
                            """INSERT INTO staging.events
                               (schema_version,simulation_id,event_id,sequence,event_type,timestamp,data)
                               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                            (event["schema_version"], event["simulation_id"], event["event_id"],
                             event["sequence"], kind, _utc(event["timestamp"]), Json(data)),
                        )
                        if kind == "AIRCRAFT_POSITION_UPDATED":
                            cur.execute(
                                """INSERT INTO curated.aircraft_tracking
                                   (event_id,simulation_id,sequence,timestamp,aircraft_id,flight_id,x,y,
                                    heading_deg,altitude_m,speed_kmh,flight_phase,on_ground,path_id,
                                    path_variant,path_distance,gate_id)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                                (event["event_id"], event["simulation_id"], event["sequence"],
                                 _utc(event["timestamp"]), data["aircraft_id"], data["flight_id"],
                                 data["x"], data["y"], data["heading_deg"], data["altitude_m"],
                                 data["speed_kmh"], data["flight_phase"], data["on_ground"],
                                 data["path_id"], data["path_variant"], data["path_distance"], data["gate_id"]),
                            )
                        elif kind == "FLIGHT_EVENT":
                            cur.execute(
                                """INSERT INTO curated.flight_events
                                   (event_id,simulation_id,sequence,timestamp,aircraft_id,flight_id,
                                    event_type,gate_id,reason,estimated_time)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                                (event["event_id"], event["simulation_id"], event["sequence"],
                                 _utc(event["timestamp"]), data["aircraft_id"], data["flight_id"],
                                 data["event_type"], data["gate_id"], data["reason"],
                                 _utc(data["estimated_time"]) if data["estimated_time"] else None),
                            )
                        processed += 1
                _run_status(conn, run_id, start, end, now, "SUCCEEDED", processed,
                            rejected, duplicates, latest)
        except Exception as exc:
            LOG.exception("microbatch database transaction failed batch_id=%s", batch_id)
            with conn:
                _run_status(conn, run_id, start, end, now, "FAILED", 0, 0, 0,
                            latest, str(exc)[:2000])
            raise
        LOG.info("batch committed batch_id=%s accepted=%s rejected=%s duplicates=%s",
                 batch_id, processed, rejected, duplicates)
        return {"processed": processed, "rejected": rejected,
                "duplicates": duplicates, "quarantine": [
                    {"event": {k: v for k, v in e.items() if not k.startswith("_")},
                     "reason": e["_rejection_reason"]}
                    for e in ordered if "_rejection_reason" in e
                ]}
    finally:
        conn.close()
