"""Transactional staging, curated and pipeline-run PostgreSQL writer."""

import os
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


def _run_sql(cur, run_id, started, interval, status, count, rejected, duplicates, latest, error=None):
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
        (str(run_id), PIPELINE, *interval, started,
         None if status == "RUNNING" else now, status, count, rejected, duplicates, latest, error),
    )


def begin_run(run_id, started, interval):
    conn = connect()
    try:
        with conn, conn.cursor() as cur:
            _run_sql(cur, run_id, started, interval, "RUNNING", 0, 0, 0, None)
    finally:
        conn.close()


def finish_run(run_id, started, interval, rows, rejected_count, latest=None, error=None):
    conn = connect()
    try:
        with conn, conn.cursor() as cur:
            if error is not None:
                _run_sql(cur, run_id, started, interval, "FAILED", 0, rejected_count, 0, latest, error[:2000])
                return
            # Serialize writes with one-shot jobs so the duplicate count and upserts agree.
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s), 0)", (PIPELINE,))
            duplicates = 0
            latest = None
            for row in rows:
                values = tuple(row[field] for field in FIELDS)
                stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                latest = max(latest, stamp) if latest else stamp
                cur.execute("SELECT 1 FROM staging.weather WHERE airport_id=%s AND timestamp=%s", values[:2])
                duplicates += cur.fetchone() is not None
                for table in ("staging.weather", "curated.weather_observations"):
                    cur.execute(
                        f"""INSERT INTO {table} ({','.join(FIELDS)}) VALUES ({VALUE_MARKS})
                            ON CONFLICT (airport_id,timestamp) DO UPDATE SET {UPSERT}""",
                        values,
                    )
            _run_sql(cur, run_id, started, interval, "SUCCEEDED", len(rows), rejected_count, duplicates, latest)
    finally:
        conn.close()
