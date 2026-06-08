"""Event publisher with transactional outbox support.

Usage in a service:
    # Inside the SAME DB transaction that creates the resource:
    outbox.append(event)

    # A background worker picks it up and calls:
    publisher.publish(envelope)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from redis.asyncio import Redis

from osint_common.events.types import EventEnvelope

_STREAM_PREFIX = "osint:events:"


class EventPublisher(Protocol):
    """Push an event onto its stream. Implementations: RedisStreamsPublisher, FakePublisher."""

    async def publish(self, envelope: EventEnvelope) -> str: ...


@dataclass(slots=True)
class RedisStreamsPublisher:
    """Publishes to Redis Streams, one stream per aggregate type.

    Stream name: `osint:events:<aggregate_type>` (e.g. `osint:events:user`).
    """

    redis: Redis
    max_stream_length: int = 100_000

    async def publish(self, envelope: EventEnvelope) -> str:
        stream = f"{_STREAM_PREFIX}{envelope.aggregate_type}"
        payload = {
            "envelope": envelope.model_dump_json(),
        }
        msg_id: bytes | str = await self.redis.xadd(
            stream,
            payload,  # type: ignore[arg-type]  # redis xadd accepte des valeurs str
            maxlen=self.max_stream_length,
            approximate=True,
        )
        return msg_id.decode() if isinstance(msg_id, bytes) else msg_id


class OutboxRepository(Protocol):
    """Persistence boundary for the outbox table."""

    async def fetch_unpublished(self, limit: int) -> list[tuple[int, EventEnvelope]]: ...
    async def mark_published(self, outbox_id: int) -> None: ...
    async def increment_attempts(self, outbox_id: int) -> None: ...


@dataclass(slots=True)
class OutboxPublisher:
    """Background loop that drains outbox rows into Redis Streams.

    Run inside an ARQ worker or as a sidecar task.
    """

    outbox: OutboxRepository
    publisher: EventPublisher
    batch_size: int = 100

    async def run_once(self) -> int:
        """Drain one batch. Returns number of events published.

        Errors during publish are caught per-event so a bad event doesn't block
        the entire outbox.
        """
        rows = await self.outbox.fetch_unpublished(self.batch_size)
        sent = 0
        for outbox_id, envelope in rows:
            try:
                await self.publisher.publish(envelope)
            except Exception:
                await self.outbox.increment_attempts(outbox_id)
                continue
            await self.outbox.mark_published(outbox_id)
            sent += 1
        return sent

    @staticmethod
    def serialize_payload(envelope: EventEnvelope) -> str:
        return json.dumps(envelope.model_dump(mode="json"), separators=(",", ":"))
