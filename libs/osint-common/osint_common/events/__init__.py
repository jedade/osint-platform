"""Event-driven inter-service communication via Redis Streams.

Why Redis Streams (and not Kafka / RabbitMQ for now):
- Already in our stack (cache + rate-limit + queue).
- Persistent log with consumer groups, message acknowledgement, replay.
- Sufficient for Phase 1 throughput; can be replaced behind this facade later.

Pattern: Transactional Outbox.
- Services write an event row to `outbox_events` in the SAME DB transaction as
  the state change. A background publisher polls the outbox and forwards to
  Redis Streams, marking the event as published. This guarantees at-least-once
  delivery without dual-write races.

Receivers MUST be idempotent (deduplicate by `event_id`).
"""

from osint_common.events.publisher import EventPublisher, OutboxPublisher
from osint_common.events.types import EventEnvelope, EventType

__all__ = [
    "EventEnvelope",
    "EventPublisher",
    "EventType",
    "OutboxPublisher",
]
