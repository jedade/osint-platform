"""Email-verification token storage."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.db.models import EmailVerification


class EmailVerificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        user_id: UUID,
        token_hash: str,
        ttl_seconds: int = 86_400,  # 24h
        ip: str | None = None,
    ) -> EmailVerification:
        row = EmailVerification(
            id=uuid4(),
            user_id=user_id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
            ip_address=ip,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def get_by_hash(self, token_hash: str) -> EmailVerification | None:
        stmt = select(EmailVerification).where(EmailVerification.token_hash == token_hash)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def consume(self, token_id: UUID) -> None:
        await self._s.execute(
            update(EmailVerification)
            .where(EmailVerification.id == token_id, EmailVerification.used_at.is_(None))
            .values(used_at=datetime.now(timezone.utc))
        )
