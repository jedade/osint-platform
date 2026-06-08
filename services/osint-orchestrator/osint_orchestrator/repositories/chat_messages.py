"""ChatMessage rows — append-only conversation log per scan."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import ChatMessage


class ChatMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_for_scan(self, scan_id: UUID, *, limit: int = 200) -> list[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.scan_id == scan_id)
            .order_by(ChatMessage.created_at)
            .limit(limit)
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def append_user(
        self,
        *,
        scan_id: UUID,
        org_id: UUID,
        user_id: UUID,
        content_md: str,
    ) -> ChatMessage:
        row = ChatMessage(
            scan_id=scan_id,
            org_id=org_id,
            user_id=user_id,
            role="user",
            content_md=content_md,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def append_assistant(
        self,
        *,
        scan_id: UUID,
        org_id: UUID,
        content_md: str,
        provider: str,
        model: str,
        prompt_version: str,
        latency_ms: int | None,
    ) -> ChatMessage:
        row = ChatMessage(
            scan_id=scan_id,
            org_id=org_id,
            user_id=None,
            role="assistant",
            content_md=content_md,
            provider=provider,
            model=model,
            prompt_version=prompt_version,
            latency_ms=latency_ms,
        )
        self._s.add(row)
        await self._s.flush()
        return row
