"""Deterministically rebuild the two analytics facts from curated source data."""

import logging
import os
import sys
import uuid
from datetime import datetime, timezone

import psycopg2


PIPELINE = "statistics"
LOG = logging.getLogger("aeroflow.analytics_batch")

FLIGHT_FACTS_SQL = """
WITH flight_source AS (
    SELECT f.flight_id, f.direction, f.scheduled_departure, f.scheduled_arrival,
           aircraft.airline_id,
           CASE WHEN f.direction = 'ARRIVAL' THEN f.scheduled_arrival
                ELSE f.scheduled_departure END AS scheduled_time,
           CASE WHEN f.direction = 'ARRIVAL' THEN 'LANDED' ELSE 'TAKEOFF' END AS milestone,
           airport.timezone
    FROM operational.flights f
    JOIN operational.aircraft aircraft USING (aircraft_id)
    LEFT JOIN operational.airport airport
      ON airport.airport_id = CASE WHEN f.direction = 'ARRIVAL'
                                   THEN f.destination_airport ELSE f.origin_airport END
), lifecycle AS (
    SELECT f.*,
           actual.timestamp AS actual_time,
           terminal.event_type AS terminal_type,
           started.started,
           cause.reason
    FROM flight_source f
    LEFT JOIN LATERAL (
        SELECT e.timestamp
        FROM curated.flight_events e
        WHERE e.flight_id = f.flight_id AND e.event_type = f.milestone
        ORDER BY e.timestamp DESC, e.sequence DESC
        LIMIT 1
    ) actual ON true
    LEFT JOIN LATERAL (
        SELECT e.event_type
        FROM curated.flight_events e
        WHERE e.flight_id = f.flight_id
          AND e.event_type IN ('LANDED','TAKEOFF','FLIGHT_CANCELLED')
        ORDER BY e.timestamp DESC, e.sequence DESC
        LIMIT 1
    ) terminal ON true
    LEFT JOIN LATERAL (
        SELECT EXISTS (
            SELECT 1 FROM curated.flight_events e
            WHERE e.flight_id = f.flight_id
              AND e.event_type NOT IN ('FLIGHT_ESTIMATE_UPDATED','FLIGHT_DELAYED')
        ) AS started
    ) started ON true
    LEFT JOIN LATERAL (
        SELECT e.reason
        FROM curated.flight_events e
        WHERE e.flight_id = f.flight_id
          AND e.event_type IN ('FLIGHT_DELAYED','FLIGHT_CANCELLED')
          AND e.reason IS NOT NULL
        ORDER BY e.timestamp DESC, e.sequence DESC
        LIMIT 1
    ) cause ON true
)
SELECT flight_id,
       COALESCE((scheduled_time AT TIME ZONE timezone)::date,
                scheduled_time::date) AS date,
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
"""


def connect():
    return psycopg2.connect(
        host=os.environ["PGHOST"], port=os.getenv("PGPORT", "5432"),
        dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"], connect_timeout=10,
        application_name=PIPELINE,
    )


def _monitor(conn, run_id, started, status, processed=0, rejected=0,
             duplicates=0, latest=None, error=None, interval_start=None):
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
        """, (str(run_id), PIPELINE, interval_start or started, latest or started, started,
              datetime.now(timezone.utc) if status != "RUNNING" else None,
              status, processed, rejected, duplicates, latest, error))


def refresh() -> dict:
    run_id = uuid.uuid4()
    started = datetime.now(timezone.utc)
    conn = connect()
    try:
        with conn:
            _monitor(conn, run_id, started, "RUNNING")

        with conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                cur.execute(f"""
                    SELECT (SELECT count(*) FROM ({FLIGHT_FACTS_SQL}) facts),
                           (SELECT count(DISTINCT flight_id) FROM ({FLIGHT_FACTS_SQL}) facts),
                           (SELECT count(*) FROM operational.flights),
                           (SELECT count(*) FROM ({FLIGHT_FACTS_SQL}) facts
                              WHERE date IS NULL OR scheduled_time IS NULL OR airline_id IS NULL),
                           (SELECT count(*) FROM ({GATE_FACTS_SQL}) facts
                              WHERE gate_id IS NULL OR released_at < occupied_at),
                           (SELECT count(*) FROM (
                              SELECT gate_id,aircraft_id,occupied_at FROM ({GATE_FACTS_SQL}) facts
                              GROUP BY gate_id,aircraft_id,occupied_at HAVING count(*) > 1
                           ) duplicates),
                           (SELECT count(*) FROM curated.flight_events
                              WHERE event_type='GATE_OCCUPIED' AND gate_id IS NULL),
                           (SELECT min(timestamp) FROM curated.flight_events),
                           (SELECT max(timestamp) FROM curated.flight_events)
                """)
                (flight_rows, unique_flights, source_flights, invalid_flights,
                 invalid_intervals, duplicate_intervals, unkeyed_occupancy,
                 first_event, latest_event) = cur.fetchone()
                issues = []
                if flight_rows != source_flights or unique_flights != flight_rows:
                    issues.append(f"flight fact grain mismatch source={source_flights} facts={flight_rows}")
                if invalid_flights:
                    issues.append(f"invalid flight facts={invalid_flights}")
                if invalid_intervals or duplicate_intervals or unkeyed_occupancy:
                    issues.append("gate interval quality gate failed: "
                                  f"invalid={invalid_intervals} duplicate={duplicate_intervals} "
                                  f"occupancy_without_gate={unkeyed_occupancy}")
                if issues:
                    raise RuntimeError("; ".join(issues))

                cur.execute("""
                    INSERT INTO analytics.dim_date(date)
                    SELECT DISTINCT date FROM (
                """ + FLIGHT_FACTS_SQL + ") facts ON CONFLICT DO NOTHING")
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
                cur.execute("""
                    INSERT INTO analytics.fact_flight
                      (flight_id,date,airline_id,direction,scheduled_time,actual_time,status,delay_minutes,reason)
                """ + FLIGHT_FACTS_SQL + " ORDER BY date,flight_id")
                cur.execute("""
                    INSERT INTO analytics.fact_gate_usage
                      (gate_id,aircraft_id,occupied_at,airline_id,released_at)
                """ + GATE_FACTS_SQL + " ORDER BY occupied_at,gate_id,aircraft_id")
                gate_rows = cur.rowcount
                fact_count = flight_rows + gate_rows
                _monitor(conn, run_id, started, "SUCCEEDED", processed=fact_count,
                         latest=latest_event, interval_start=first_event)
        result = {"run_id": str(run_id), "flight_facts": flight_rows,
                  "gate_intervals": gate_rows,
                  "latest_event_at": latest_event.isoformat() if latest_event else None}
        LOG.info("analytics facts published %s", result)
        return result
    except Exception as exc:
        LOG.exception("analytics fact refresh failed run_id=%s", run_id)
        try:
            with conn:
                _monitor(conn, run_id, started, "FAILED", error=str(exc)[:2000])
        except Exception:
            LOG.exception("could not persist analytics failure run_id=%s", run_id)
        raise
    finally:
        conn.close()


def main() -> int:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        refresh()
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main())
