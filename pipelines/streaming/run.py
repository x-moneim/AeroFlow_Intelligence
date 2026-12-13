"""Spark Structured Streaming entrypoint for simulation events."""

import base64
import logging
import os
from pathlib import Path

from pyspark.sql import SparkSession

from archive import archive_records
from database_writer import write_batch
from schema_validation import make_validator, validate_payload


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
LOG = logging.getLogger("aeroflow.streaming")


def _base64(value: bytes | None) -> str | None:
    return base64.b64encode(value).decode("ascii") if value is not None else None


def main():
    topic = os.getenv("KAFKA_TOPIC", "aeroflow.simulation.events.v1")
    brokers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    checkpoint = "/checkpoints/simulation-events-v1"
    raw_dir = Path("/storage/raw/simulation-events-v1")
    quarantine_dir = Path("/storage/quarantine/simulation-events-v1")
    raw_dir.mkdir(parents=True, exist_ok=True)
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    validator = make_validator()
    spark = (SparkSession.builder.appName("aeroflow-simulation-events-v1")
             .config("spark.sql.shuffle.partitions", "2").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    source = (spark.readStream.format("kafka")
              .option("kafka.bootstrap.servers", brokers)
              .option("subscribe", topic)
              .option("kafka.group.id", "aeroflow-streaming-v1")
              .option("kafka.session.timeout.ms", "10000")
              .option("startingOffsets", "earliest")
              .option("failOnDataLoss", "true")
              .option("maxOffsetsPerTrigger", "5000")
              .load().selectExpr("key", "value", "topic", "partition", "offset",
                                 "unix_millis(timestamp) AS timestamp_ms", "timestampType"))

    def process_batch(frame, batch_id):
        rows = frame.orderBy("topic", "partition", "offset").collect()
        if not rows:
            return

        raw_records = [
            {"topic": row["topic"], "partition": row["partition"], "offset": row["offset"],
             "timestamp_ms": row["timestamp_ms"], "timestamp_type": row["timestampType"],
             "key_base64": _base64(row["key"]), "payload_base64": _base64(row["value"])}
            for row in rows
        ]
        archive_records(raw_dir, raw_records)

        records = []
        for raw, row in zip(raw_records, rows, strict=True):
            event, reason = validate_payload(row["value"], row["key"], validator)
            records.append((raw, event, reason))
        processed, rejected, duplicates = write_batch(records, quarantine_dir)
        LOG.info("microbatch complete batch_id=%s input=%s accepted=%s rejected=%s duplicates=%s",
                 batch_id, len(rows), processed, rejected, duplicates)

    query = (source.writeStream.foreachBatch(process_batch)
             .option("checkpointLocation", checkpoint).start())
    LOG.info("stream started brokers=%s topic=%s group=%s checkpoint=%s",
             brokers, topic, "aeroflow-streaming-v1", checkpoint)
    query.awaitTermination()


if __name__ == "__main__":
    main()
