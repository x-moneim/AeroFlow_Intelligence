#!/bin/sh
set -eu

topic=${AEROFLOW_KAFKA_TOPIC:-aeroflow.simulation.events.v1}
retention_ms=${KAFKA_LOG_RETENTION_MS:-604800000}
bootstrap=${AEROFLOW_KAFKA_BOOTSTRAP_SERVERS:-kafka:9092}
mode=${1:-}
set -- /opt/kafka/bin/kafka-topics.sh --bootstrap-server "$bootstrap" --create --if-not-exists \
  --topic "$topic" --partitions 1 --replication-factor 1 \
  --config "retention.ms=$retention_ms" --config "message.timestamp.type=LogAppendTime"

# The readiness probe creates missing topics. Manual runs also update existing settings.
if [ "$mode" = "--ensure" ]; then
  exec "$@"
fi

"$@"
/opt/kafka/bin/kafka-configs.sh --bootstrap-server "$bootstrap" --alter \
  --entity-type topics --entity-name "$topic" \
  --add-config "retention.ms=$retention_ms,message.timestamp.type=LogAppendTime"
