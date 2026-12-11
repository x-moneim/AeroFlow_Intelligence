"""Kafka delivery for already-created simulation events; no event generation here."""

import json
import logging
from math import isfinite
import os
import time

from confluent_kafka import Producer


class DeliveryError(RuntimeError):
    """An event was not acknowledged; later events were not sent."""


class EventProducer:
    def __init__(self, *, bootstrap_servers: str, topic: str,
                 max_attempts: int = 3, delivery_timeout_s: float = 10.0,
                 retry_backoff_s: float = 1.0) -> None:
        if not bootstrap_servers or not topic or max_attempts < 1:
            raise ValueError("Kafka bootstrap servers, topic and positive attempts are required")
        if not isfinite(delivery_timeout_s) or delivery_timeout_s <= 0:
            raise ValueError("delivery timeout must be positive and finite")
        if not isfinite(retry_backoff_s) or retry_backoff_s < 0:
            raise ValueError("retry backoff must be nonnegative and finite")
        self.topic = topic
        self.max_attempts = max_attempts
        self.delivery_timeout_s = delivery_timeout_s
        self.retry_backoff_s = retry_backoff_s
        self.active_event_id: str | None = None
        self.client = Producer({
            "bootstrap.servers": bootstrap_servers,
            "acks": "all",
            "enable.idempotence": True,
            "max.in.flight.requests.per.connection": 1,
            "retries": max_attempts,
            "message.timeout.ms": max(1000, int(delivery_timeout_s * 1000)),
        })

    @classmethod
    def from_env(cls) -> "EventProducer":
        return cls(
            bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
            topic=os.getenv("KAFKA_TOPIC", "aeroflow.simulation.events.v1"),
            max_attempts=int(os.getenv("KAFKA_MAX_ATTEMPTS", "3")),
            delivery_timeout_s=float(os.getenv("KAFKA_DELIVERY_TIMEOUT_S", "10")),
            retry_backoff_s=float(os.getenv("KAFKA_RETRY_BACKOFF_S", "1")),
        )

    def publish(self, events: list[dict]) -> None:
        for index, event in enumerate(events):
            try:
                self._publish_one(event)
            except Exception as error:
                remaining = len(events) - index - 1
                raise DeliveryError(
                    f"event_id={event['event_id']} sequence={event['sequence']} not acknowledged; "
                    f"{remaining} later event(s) in this tick were not sent"
                ) from error

    def _publish_one(self, event: dict) -> None:
        event_id = event["event_id"]
        key = event["data"]["aircraft_id"].encode("utf-8")
        value = json.dumps(event, ensure_ascii=False, allow_nan=False,
                           separators=(",", ":")).encode("utf-8")
        self.active_event_id = event_id
        for attempt in range(1, self.max_attempts + 1):
            outcome: list[object] = []

            def on_delivery(error, _message) -> None:
                outcome.append(error)

            try:
                # Kafka assigns the broker append timestamp; envelope timestamp is untouched.
                self.client.produce(self.topic, key=key, value=value, on_delivery=on_delivery)
            except Exception as error:
                outcome.append(error)
            if not outcome:
                # Allow the client message timeout callback to run before treating
                # the outcome as unknown and stopping the stream.
                deadline = time.monotonic() + self.delivery_timeout_s + 1.0
                while not outcome and time.monotonic() < deadline:
                    self.client.poll(min(0.5, max(0.0, deadline - time.monotonic())))
                if not outcome:
                    # An in-flight record may still reach Kafka. Stop in sequence order;
                    # replay must deduplicate the unchanged event_id if the result is unknown.
                    raise DeliveryError(f"event_id={event_id} delivery result unknown after timeout")
            if outcome[0] is None:
                self.active_event_id = None
                return
            logging.warning("Kafka delivery attempt %s/%s failed for event_id=%s: %s",
                            attempt, self.max_attempts, event_id, outcome[0])
            if attempt < self.max_attempts:
                time.sleep(self.retry_backoff_s * attempt)
        raise DeliveryError(f"event_id={event_id} failed after {self.max_attempts} attempts")

    def close(self) -> None:
        remaining = self.client.flush(self.delivery_timeout_s)
        if remaining:
            raise DeliveryError(
                f"{remaining} Kafka message(s) remained unacknowledged at shutdown; "
                f"active_event_id={self.active_event_id}"
            )
