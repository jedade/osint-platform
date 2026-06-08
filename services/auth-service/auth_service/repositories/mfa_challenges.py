"""MFA challenge storage (email OOB, NIST §5.1.3)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.db.models import MFAChallenge


class MFAChallengeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        user_id: UUID,
        purpose: str,
        code_hash: str,
        ttl_seconds: int,
        ip: str | None,
        user_agent: str | None,
        max_attempts: int = 5,
    ) -> MFAChallenge:
        row = MFAChallenge(
            id=uuid4(),
            user_id=user_id,
            purpose=purpose,
            code_hash=code_hash,
            max_attempts=max_attempts,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
            ip_address=ip,
            user_agent=user_agent,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def get_active(self, challenge_id: UUID) -> MFAChallenge | None:
        return await self._s.get(MFAChallenge, challenge_id)

    async def increment_attempts(self, challenge_id: UUID) -> int:
        result = await self._s.execute(
            update(MFAChallenge)
            .where(MFAChallenge.id == challenge_id)
            .values(attempts=MFAChallenge.attempts + 1)
            .returning(MFAChallenge.attempts)
        )
        row = result.first()
        return row[0] if row else 0

    async def consume(self, challenge_id: UUID) -> None:
        await self._s.execute(
            update(MFAChallenge)
            .where(MFAChallenge.id == challenge_id, MFAChallenge.consumed_at.is_(None))
            .values(consumed_at=datetime.now(timezone.utc))
        )

    async def invalidate_pending(self, user_id: UUID, purpose: str) -> None:
        """Mark existing pending challenges as consumed (e.g. when issuing a new one)."""
        await self._s.execute(
            update(MFAChallenge)
            .where(
                MFAChallenge.user_id == user_id,
                MFAChallenge.purpose == purpose,
                MFAChallenge.consumed_at.is_(None),
            )
            .values(consumed_at=datetime.now(timezone.utc))
        )

    async def latest_pending(self, user_id: UUID, purpose: str) -> MFAChallenge | None:
        stmt = (
            select(MFAChallenge)
            .where(
                MFAChallenge.user_id == user_id,
                MFAChallenge.purpose == purpose,
                MFAChallenge.consumed_at.is_(None),
            )
            .order_by(MFAChallenge.created_at.desc())
            .limit(1)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()
