"""Transactional outbox for domain events.

Insert happens in the SAME transaction that mutates state; a background worker
forwards rows to Redis Streams (see domain/outbox_publisher.py).
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from osint_common.events import EventEnvelope

from auth_service.db.models import OutboxEvent


class OutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def append(self, envelope: EventEnvelope) -> None:
        self._s.add(
            OutboxEvent(
                aggregate_type=envelope.aggregate_type,
                aggregate_id=envelope.aggregate_id,
                event_type=envelope.event_type.value,
                payload=envelope.model_dump(mode="json"),
            )
        )

    async def fetch_unpublished(self, limit: int = 100) -> list[tuple[int, EventEnvelope]]:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.created_at)
            .limit(limit)
        )
        rows = (await self._s.execute(stmt)).scalars().all()
        return [(r.id, EventEnvelope.model_validate(r.payload)) for r in rows]

    async def mark_published(self, outbox_id: int) -> None:
        await self._s.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id == outbox_id)
            .values(published_at=datetime.now(timezone.utc))
        )

    async def increment_attempts(self, outbox_id: int) -> None:
        await self._s.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id == outbox_id)
            .values(publish_attempts=OutboxEvent.publish_attempts + 1)
        )
