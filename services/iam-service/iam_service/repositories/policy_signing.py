"""Policy-signing challenge storage (OTP)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import PolicySigningChallenge


class PolicySigningRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def invalidate_pending(self, *, organization_id: UUID, user_id: UUID) -> None:
        await self._s.execute(
            update(PolicySigningChallenge)
            .where(
                PolicySigningChallenge.organization_id == organization_id,
                PolicySigningChallenge.user_id == user_id,
                PolicySigningChallenge.consumed_at.is_(None),
            )
            .values(consumed_at=datetime.now(timezone.utc))
        )

    async def create(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        code_hash: str,
        policy_version: str,
        policy_locale: str,
        ttl_seconds: int,
        ip: str | None,
        user_agent: str | None,
    ) -> PolicySigningChallenge:
        row = PolicySigningChallenge(
            id=uuid4(),
            organization_id=organization_id,
            user_id=user_id,
            code_hash=code_hash,
            policy_version=policy_version,
            policy_locale=policy_locale,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
            ip_address=ip,
            user_agent=user_agent,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def latest_pending(
        self, *, organization_id: UUID, user_id: UUID
    ) -> PolicySigningChallenge | None:
        stmt = (
            select(PolicySigningChallenge)
            .where(
                PolicySigningChallenge.organization_id == organization_id,
                PolicySigningChallenge.user_id == user_id,
                PolicySigningChallenge.consumed_at.is_(None),
            )
            .order_by(PolicySigningChallenge.created_at.desc())
            .limit(1)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def increment_attempts(self, challenge_id: UUID) -> int:
        result = await self._s.execute(
            update(PolicySigningChallenge)
            .where(PolicySigningChallenge.id == challenge_id)
            .values(attempts=PolicySigningChallenge.attempts + 1)
            .returning(PolicySigningChallenge.attempts)
        )
        row = result.first()
        return row[0] if row else 0

    async def consume(self, challenge_id: UUID) -> None:
        await self._s.execute(
            update(PolicySigningChallenge)
            .where(
                PolicySigningChallenge.id == challenge_id,
                PolicySigningChallenge.consumed_at.is_(None),
            )
            .values(consumed_at=datetime.now(timezone.utc))
        )
