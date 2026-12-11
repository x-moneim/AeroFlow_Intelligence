#!/bin/sh
set -eu

topic=aeroflow.simulation.events.v1
retention_ms=${KAFKA_RETENTION_MS:-604800000}
bootstrap=kafka:9092
/opt/kafka/bin/kafka-topics.sh --bootstrap-server "$bootstrap" --create --if-not-exists \
  --topic "$topic" --partitions 1 --replication-factor 1 \
  --config "retention.ms=$retention_ms" --config "message.timestamp.type=LogAppendTime"
/opt/kafka/bin/kafka-configs.sh --bootstrap-server "$bootstrap" --alter \
  --entity-type topics --entity-name "$topic" \
  --add-config "retention.ms=$retention_ms,message.timestamp.type=LogAppendTime"
