"""Active sessions (ASVS V7)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.db.models import ActiveSession


class ActiveSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        user_id: UUID,
        refresh_token_id: UUID,
        device_fingerprint: str | None,
        device_label: str | None,
        ip: str | None,
        user_agent: str | None,
        aal: str,
        idle_timeout_minutes: int,
        absolute_timeout_hours: int,
    ) -> ActiveSession:
        now = datetime.now(UTC)
        row = ActiveSession(
            id=uuid4(),
            user_id=user_id,
            refresh_token_id=refresh_token_id,
            device_fingerprint=device_fingerprint,
            device_label=device_label,
            ip_address=ip,
            user_agent=user_agent,
            aal=aal,
            idle_timeout_minutes=idle_timeout_minutes,
            absolute_timeout_at=now + timedelta(hours=absolute_timeout_hours),
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def list_for_user(self, user_id: UUID) -> list[ActiveSession]:
        stmt = select(ActiveSession).where(ActiveSession.user_id == user_id)
        return list((await self._s.execute(stmt)).scalars().all())

    async def delete_for_user(self, user_id: UUID) -> int:
        result = await self._s.execute(
            delete(ActiveSession)
            .where(ActiveSession.user_id == user_id)
            .returning(ActiveSession.id)
        )
        return len(result.fetchall())

    async def delete_by_refresh_token(self, refresh_token_id: UUID) -> None:
        await self._s.execute(
            delete(ActiveSession).where(ActiveSession.refresh_token_id == refresh_token_id)
        )
