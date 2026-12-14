"""Rebuild the analytics facts as of a processing interval's end."""

import argparse
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import psycopg2


PIPELINE = "statistics"
LOG = logging.getLogger("aeroflow.analytics_batch")

FLIGHT_SOURCE_SQL = """
WITH flight_creation AS (
    SELECT data->>'flight_id' AS flight_id, min(timestamp) AS created_at
    FROM staging.events
    WHERE event_type = 'FLIGHT_CREATED'
    GROUP BY data->>'flight_id'
)
SELECT f.flight_id, f.direction, f.aircraft_id,
       schedule.scheduled_time, airport.timezone,
       CASE WHEN f.direction = 'ARRIVAL' THEN 'LANDED' ELSE 'TAKEOFF' END AS milestone
FROM operational.flights f
CROSS JOIN LATERAL (
    SELECT CASE WHEN f.direction = 'ARRIVAL' THEN f.scheduled_arrival
                ELSE f.scheduled_departure END AS scheduled_time
) schedule
LEFT JOIN operational.airport airport
  ON airport.airport_id = CASE WHEN f.direction = 'ARRIVAL'
                               THEN f.destination_airport ELSE f.origin_airport END
LEFT JOIN flight_creation created USING (flight_id)
WHERE COALESCE(created.created_at, schedule.scheduled_time) < %(end)s
"""

FLIGHT_FACTS_SQL = f"""
WITH flight_source AS ({FLIGHT_SOURCE_SQL}), lifecycle AS (
    SELECT f.*, aircraft.airline_id,
           CASE WHEN terminal.event_type = f.milestone THEN terminal.timestamp END AS actual_time,
           terminal.event_type AS terminal_type, started.started,
           CASE WHEN terminal.event_type = 'FLIGHT_CANCELLED' THEN terminal.reason
                ELSE delay.reason END AS reason
    FROM flight_source f
    JOIN operational.aircraft aircraft USING (aircraft_id)
    LEFT JOIN LATERAL (
        SELECT e.event_type, e.timestamp, e.sequence, e.event_id, e.reason
        FROM curated.flight_events e
        WHERE e.flight_id = f.flight_id
          AND e.timestamp < %(end)s
          AND e.event_type IN (f.milestone, 'FLIGHT_CANCELLED')
        ORDER BY e.timestamp DESC, e.sequence DESC, e.event_id DESC
        LIMIT 1
    ) terminal ON true
    LEFT JOIN LATERAL (
        SELECT EXISTS (
            SELECT 1 FROM curated.flight_events e
            WHERE e.flight_id = f.flight_id
              AND e.timestamp < %(end)s
              AND e.event_type NOT IN ('FLIGHT_ESTIMATE_UPDATED','FLIGHT_DELAYED')
        ) AS started
    ) started ON true
    LEFT JOIN LATERAL (
        SELECT e.reason
        FROM curated.flight_events e
        WHERE e.flight_id = f.flight_id
          AND e.timestamp < %(end)s
          AND e.event_type = 'FLIGHT_DELAYED'
          AND e.reason IS NOT NULL
          AND (terminal.event_id IS NULL OR (e.timestamp, e.sequence, e.event_id) <
              (terminal.timestamp, terminal.sequence, terminal.event_id))
        ORDER BY e.timestamp DESC, e.sequence DESC, e.event_id DESC
        LIMIT 1
    ) delay ON true
)
SELECT flight_id,
       COALESCE((scheduled_time AT TIME ZONE timezone)::date,
                (scheduled_time AT TIME ZONE 'UTC')::date) AS date,
       airline_id, direction, scheduled_time, actual_time,
       CASE WHEN terminal_type = 'FLIGHT_CANCELLED' THEN 'CANCELLED'
            WHEN terminal_type = milestone THEN 'COMPLETED'
            WHEN started THEN 'IN_PROGRESS'
            ELSE 'SCHEDULED' END AS status,
       CASE WHEN actual_time IS NULL THEN NULL
            ELSE EXTRACT(EPOCH FROM (actual_time - scheduled_time)) / 60.0 END AS delay_minutes,
       reason
FROM lifecycle
"""

GATE_FACTS_SQL = """
SELECT occupied.gate_id, occupied.aircraft_id, occupied.timestamp AS occupied_at,
       aircraft.airline_id, released.timestamp AS released_at
FROM curated.flight_events occupied
JOIN operational.aircraft aircraft USING (aircraft_id)
LEFT JOIN LATERAL (
    SELECT candidate.timestamp
    FROM curated.flight_events candidate
    WHERE candidate.simulation_id = occupied.simulation_id
      AND candidate.aircraft_id = occupied.aircraft_id
      AND candidate.gate_id = occupied.gate_id
      AND candidate.event_type = 'GATE_RELEASED'
      AND candidate.timestamp < %(end)s
      AND (candidate.timestamp, candidate.sequence) >
          (occupied.timestamp, occupied.sequence)
      AND NOT EXISTS (
          SELECT 1 FROM curated.flight_events next_occupied
          WHERE next_occupied.simulation_id = occupied.simulation_id
            AND next_occupied.aircraft_id = occupied.aircraft_id
            AND next_occupied.gate_id = occupied.gate_id
            AND next_occupied.event_type = 'GATE_OCCUPIED'
            AND (next_occupied.timestamp, next_occupied.sequence) >
                (occupied.timestamp, occupied.sequence)
            AND (next_occupied.timestamp, next_occupied.sequence) <
                (candidate.timestamp, candidate.sequence)
      )
    ORDER BY candidate.timestamp, candidate.sequence
    LIMIT 1
) released ON true
WHERE occupied.event_type = 'GATE_OCCUPIED'
  AND occupied.timestamp < %(end)s
"""


def connect():
    return psycopg2.connect(
        host=os.environ["PGHOST"], port=os.getenv("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"], connect_timeout=10,
        application_name=PIPELINE,
    )


def _monitor(conn, run_id, started, interval, status, processed=0, rejected=0,
             duplicates=0, latest=None, error=None):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO monitoring.pipeline_runs
              (run_id,pipeline_name,interval_start,interval_end,started_at,finished_at,
               status,processed_count,rejected_count,duplicate_count,latest_event_at,error_message)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (run_id) DO UPDATE SET
              interval_start=EXCLUDED.interval_start, interval_end=EXCLUDED.interval_end,
              finished_at=EXCLUDED.finished_at, status=EXCLUDED.status,
              processed_count=EXCLUDED.processed_count, rejected_count=EXCLUDED.rejected_count,
              duplicate_count=EXCLUDED.duplicate_count, latest_event_at=EXCLUDED.latest_event_at,
              error_message=EXCLUDED.error_message
        """, (str(run_id), PIPELINE, *interval, started,
              datetime.now(timezone.utc) if status != "RUNNING" else None,
              status, processed, rejected, duplicates, latest, error))


def refresh(interval_start: datetime | None = None, interval_end: datetime | None = None) -> dict:
    run_id = uuid.uuid4()
    started = datetime.now(timezone.utc)
    if interval_start is None and interval_end is None:
        interval_start = interval_end = started
    if (interval_start is None or interval_end is None
            or interval_start.utcoffset() is None or interval_end.utcoffset() is None
            or not interval_start <= interval_end <= started):
        raise ValueError("provide both interval bounds with time zone offsets, ordered and ending by now")
    interval = (interval_start, interval_end)
    params = {"end": interval_end}
    conn = None
    rejected = duplicates = 0
    latest_event = None
    try:
        conn = connect()
        with conn, conn.cursor() as cur:
            # The session lock outlives this transaction and precedes the snapshot.
            cur.execute("SELECT pg_advisory_lock(hashtext(%s), 0)", (PIPELINE,))
            cur.execute("""
                UPDATE monitoring.pipeline_runs
                SET status='FAILED', finished_at=GREATEST(clock_timestamp(), started_at),
                    error_message='Previous analytics attempt ended before recording a result'
                WHERE pipeline_name=%s AND status='RUNNING'
            """, (PIPELINE,))
        with conn:
            _monitor(conn, run_id, started, interval, "RUNNING")

        with conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                cur.execute("""
                    SELECT max(interval_end) FROM monitoring.pipeline_runs
                    WHERE pipeline_name=%s AND status='SUCCEEDED' AND finished_at IS NOT NULL
                """, (PIPELINE,))
                published_through, = cur.fetchone()
                if published_through is not None and interval_end < published_through:
                    _monitor(conn, run_id, started, interval, "SUCCEEDED")
                    LOG.info("analytics run skipped run_id=%s interval_end=%s published_through=%s",
                             run_id, interval_end, published_through)
                    return {"run_id": str(run_id), "published": False}

                cur.execute(f"""
                    WITH flight_facts AS ({FLIGHT_FACTS_SQL}), gate_facts AS ({GATE_FACTS_SQL})
                    SELECT (SELECT count(*) FROM flight_facts),
                           (SELECT count(DISTINCT flight_id) FROM flight_facts),
                           (SELECT count(*) FROM ({FLIGHT_SOURCE_SQL}) source),
                           (SELECT count(*) FROM flight_facts
                              WHERE date IS NULL OR scheduled_time IS NULL OR airline_id IS NULL),
                           (SELECT count(*) FROM gate_facts
                              WHERE gate_id IS NULL OR released_at < occupied_at),
                           (SELECT COALESCE(sum(copies - 1), 0)::bigint FROM (
                              SELECT count(*) AS copies FROM gate_facts
                              GROUP BY gate_id,aircraft_id,occupied_at HAVING count(*) > 1
                           ) duplicates),
                           GREATEST(
                               (SELECT max(timestamp) FROM curated.flight_events WHERE timestamp < %(end)s),
                               (SELECT max(timestamp) FROM staging.events
                                WHERE event_type='FLIGHT_CREATED' AND timestamp < %(end)s)
                           )
                """, params)
                (flight_rows, unique_flights, source_flights, invalid_flights,
                 invalid_intervals, duplicate_intervals, latest_event) = cur.fetchone()
                rejected = abs(unique_flights - source_flights) + invalid_flights + invalid_intervals
                duplicates = flight_rows - unique_flights + duplicate_intervals
                issues = []
                if flight_rows != source_flights or unique_flights != flight_rows:
                    issues.append(f"flight fact grain mismatch source={source_flights} facts={flight_rows}")
                if invalid_flights:
                    issues.append(f"invalid flight facts={invalid_flights}")
                if invalid_intervals or duplicate_intervals:
                    issues.append("gate interval quality gate failed: "
                                  f"invalid={invalid_intervals} duplicate={duplicate_intervals}")
                if issues:
                    raise RuntimeError("; ".join(issues))

                cur.execute(f"""
                    INSERT INTO analytics.dim_date(date)
                    SELECT DISTINCT date FROM ({FLIGHT_FACTS_SQL}) facts ON CONFLICT DO NOTHING
                """, params)
                cur.execute("""
                    INSERT INTO analytics.dim_airline(airline_id,name,code)
                    SELECT airline_id,name,code FROM operational.airlines
                    ON CONFLICT (airline_id) DO UPDATE
                    SET name=EXCLUDED.name, code=EXCLUDED.code
                """)
                cur.execute("""
                    INSERT INTO analytics.dim_gate(gate_id)
                    SELECT gate_id FROM operational.gates ON CONFLICT DO NOTHING
                """)

                cur.execute("DELETE FROM analytics.fact_gate_usage")
                cur.execute("DELETE FROM analytics.fact_flight")
                cur.execute(f"""
                    INSERT INTO analytics.fact_flight
                      (flight_id,date,airline_id,direction,scheduled_time,actual_time,status,delay_minutes,reason)
                    {FLIGHT_FACTS_SQL} ORDER BY date,flight_id
                """, params)
                cur.execute(f"""
                    INSERT INTO analytics.fact_gate_usage
                      (gate_id,aircraft_id,occupied_at,airline_id,released_at)
                    {GATE_FACTS_SQL} ORDER BY occupied_at,gate_id,aircraft_id
                """, params)
                gate_rows = cur.rowcount
                fact_count = flight_rows + gate_rows
                _monitor(conn, run_id, started, interval, "SUCCEEDED", processed=fact_count,
                         latest=latest_event)
        result = {"run_id": str(run_id), "published": True, "flight_facts": flight_rows,
                  "gate_intervals": gate_rows,
                  "latest_event_at": latest_event.isoformat() if latest_event else None}
        LOG.info("analytics facts published %s", result)
        return result
    except Exception as exc:
        LOG.exception("analytics fact refresh failed run_id=%s", run_id)
        if conn is not None:
            try:
                with conn:
                    _monitor(conn, run_id, started, interval, "FAILED", rejected=rejected,
                             duplicates=duplicates, latest=latest_event, error=str(exc)[:2000])
            except Exception:
                LOG.exception("could not persist analytics failure run_id=%s", run_id)
        raise
    finally:
        if conn is not None:
            conn.close()


def _parse_timestamp(value: str) -> datetime:
    # The one-shot batch image runs Python 3.10, which needs an explicit UTC offset.
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def main() -> int:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval-start", type=_parse_timestamp)
    parser.add_argument("--interval-end", type=_parse_timestamp)
    args = parser.parse_args()
    try:
        refresh(args.interval_start, args.interval_end)
        return 0
    except ValueError as error:
        parser.error(str(error))
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main())
