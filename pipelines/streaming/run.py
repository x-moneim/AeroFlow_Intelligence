"""Spark Structured Streaming entrypoint for simulation events."""

import json
import logging
import os
from pathlib import Path

from pyspark.sql import SparkSession

from database_writer import write_batch
from schema_validation import make_validator, validate_payload


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
LOG = logging.getLogger("aeroflow.streaming")


def _atomic_jsonl(target: Path, rows: list[dict]) -> None:
    temp = target.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, target)
    directory_fd = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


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
              .load().selectExpr("CAST(value AS BINARY) AS raw", "topic", "partition", "offset"))

    def process_batch(frame, batch_id):
        records = frame.orderBy("partition", "offset").collect()
        accepted, invalid, raw_records = [], [], []
        for row in records:
            raw = bytes(row["raw"])
            raw_records.append({"topic": row["topic"], "partition": row["partition"],
                                "offset": row["offset"],
                                "payload": raw.decode("utf-8", "replace")})
            event, reason = validate_payload(raw, validator)
            if reason:
                invalid.append({"topic": row["topic"], "partition": row["partition"],
                                "offset": row["offset"], "raw": raw.decode("utf-8", "replace"),
                                "reason": reason})
            else:
                accepted.append(event)
        result = write_batch(accepted, batch_id, schema_rejected=len(invalid))
        invalid.extend(result.pop("quarantine"))
        target = raw_dir / f"batch-{batch_id:020d}.jsonl"
        _atomic_jsonl(target, raw_records)
        if invalid:
            target = quarantine_dir / f"batch-{batch_id:020d}.jsonl"
            _atomic_jsonl(target, invalid)
        LOG.info("microbatch complete batch_id=%s input=%s schema_rejected=%s accepted=%s duplicates=%s",
                 batch_id, len(records), len(invalid), result["processed"], result["duplicates"])

    query = (source.writeStream.foreachBatch(process_batch)
             .option("checkpointLocation", checkpoint).start())
    LOG.info("stream started brokers=%s topic=%s group=%s checkpoint=%s",
             brokers, topic, "aeroflow-streaming-v1", checkpoint)
    query.awaitTermination()


if __name__ == "__main__":
    main()
