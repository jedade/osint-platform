"""Background worker that drains outbox_events → Redis Streams.

Runs as a co-routine started by the FastAPI lifespan (Phase 1 simple), or
as a separate ARQ worker (Phase 3 if we scale event volume).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from osint_common.events.publisher import RedisStreamsPublisher

from auth_service.repositories.outbox import OutboxRepository

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class OutboxPublisherWorker:
    session_factory: async_sessionmaker
    redis: Redis
    batch_size: int = 100
    poll_interval_seconds: float = 1.0

    async def run_forever(self) -> None:
        publisher = RedisStreamsPublisher(self.redis)
        while True:
            try:
                sent = await self._drain_once(publisher)
                if sent == 0:
                    await asyncio.sleep(self.poll_interval_seconds)
            except asyncio.CancelledError:
                logger.info("outbox_publisher_stopping")
                raise
            except Exception as e:  # noqa: BLE001
                logger.error("outbox_publisher_loop_error", error=str(e))
                await asyncio.sleep(self.poll_interval_seconds)

    async def _drain_once(self, publisher: RedisStreamsPublisher) -> int:
        sent = 0
        async with self.session_factory() as session:
            try:
                repo = OutboxRepository(session)
                rows = await repo.fetch_unpublished(self.batch_size)
                for outbox_id, envelope in rows:
                    try:
                        await publisher.publish(envelope)
                    except Exception as e:  # noqa: BLE001 — per-event isolation
                        logger.warning(
                            "outbox_publish_failed",
                            event_id=str(envelope.event_id),
                            error=str(e),
                        )
                        await repo.increment_attempts(outbox_id)
                        continue
                    await repo.mark_published(outbox_id)
                    sent += 1
                await session.commit()
            except Exception:
                await session.rollback()
                raise
        return sent
