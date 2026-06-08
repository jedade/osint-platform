"""Inbound event idempotency — record `event_id` after successful processing."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import ProcessedEvent


class ProcessedEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def mark_if_new(self, *, event_id: UUID, event_type: str) -> bool:
        """Return True if newly inserted; False if it was already processed."""
        stmt = (
            pg_insert(ProcessedEvent)
            .values(event_id=event_id, event_type=event_type)
            .on_conflict_do_nothing(index_elements=[ProcessedEvent.event_id])
            .returning(ProcessedEvent.event_id)
        )
        result = await self._s.execute(stmt)
        return result.scalar_one_or_none() is not None
