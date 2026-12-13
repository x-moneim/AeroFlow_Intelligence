"""Transactional staging, curated and pipeline-run PostgreSQL writer."""

import os
import uuid
from datetime import datetime, timezone

import psycopg2


PIPELINE = "weather-batch-v1"
FIELDS = ("airport_id", "timestamp", "temperature_c", "wind_speed_kmh", "wind_direction_deg",
          "visibility_km", "precipitation_mm", "humidity_pct", "weather_condition")
VALUE_MARKS = ",".join(["%s"] * len(FIELDS))
UPSERT = ",".join(f"{field}=EXCLUDED.{field}" for field in FIELDS[2:])


def connect():
    return psycopg2.connect(
        host=os.environ["PGHOST"], port=os.getenv("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"], connect_timeout=10,
        application_name=PIPELINE,
    )


def _run_sql(cur, run_id, started, status, count, rejected, duplicates, latest, error=None):
    now = datetime.now(timezone.utc)
    cur.execute(
        """INSERT INTO monitoring.pipeline_runs
           (run_id,pipeline_name,interval_start,interval_end,started_at,finished_at,status,
            processed_count,rejected_count,duplicate_count,latest_event_at,error_message)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (run_id) DO UPDATE SET interval_start=EXCLUDED.interval_start,
             interval_end=EXCLUDED.interval_end,finished_at=EXCLUDED.finished_at,status=EXCLUDED.status,
             processed_count=EXCLUDED.processed_count,rejected_count=EXCLUDED.rejected_count,
             duplicate_count=EXCLUDED.duplicate_count,
             latest_event_at=EXCLUDED.latest_event_at,error_message=EXCLUDED.error_message""",
        (str(run_id), PIPELINE, started, started, started,
         None if status == "RUNNING" else now, status, count, rejected, duplicates, latest, error),
    )


def begin_run(run_id, started):
    conn = connect()
    try:
        with conn, conn.cursor() as cur:
            _run_sql(cur, run_id, started, "RUNNING", 0, 0, 0, None)
    finally:
        conn.close()


def finish_run(run_id, started, rows, rejected_count, error=None):
    conn = connect()
    try:
        with conn:
            with conn.cursor() as cur:
                if error:
                    _run_sql(cur, run_id, started, "FAILED", 0, rejected_count, 0, None, error[:2000])
                    return
                stamps = [row["timestamp"] for row in rows]
                interval_start = min(stamps, default=started)
                interval_end = max(stamps, default=started)
                duplicates = 0
                # This yields a single DB transaction for staging, curated and metrics.
                for row in rows:
                    values = tuple(row[field] for field in FIELDS)
                    cur.execute("SELECT 1 FROM staging.weather WHERE airport_id=%s AND timestamp=%s",
                                (row["airport_id"], row["timestamp"]))
                    duplicates += cur.fetchone() is not None
                    for table in ("staging.weather", "curated.weather_observations"):
                        cur.execute(
                            f"""INSERT INTO {table} ({','.join(FIELDS)}) VALUES ({VALUE_MARKS})
                                ON CONFLICT (airport_id,timestamp) DO UPDATE SET {UPSERT}""",
                            values,
                        )
                now = datetime.now(timezone.utc)
                cur.execute(
                    """UPDATE monitoring.pipeline_runs SET interval_start=%s,interval_end=%s,
                       finished_at=%s,status='SUCCEEDED',processed_count=%s,rejected_count=%s,
                       duplicate_count=%s,latest_event_at=%s,error_message=NULL WHERE run_id=%s""",
                    (interval_start, interval_end, now, len(rows), rejected_count, duplicates,
                     interval_end if rows else None, str(run_id)),
                )
    finally:
        conn.close()
