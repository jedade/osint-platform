"""Refresh-token storage + family revocation.

Family rotation invariant (ASVS V7.3): each successful refresh REVOKES the old
token and issues a new one in the same `family_id`. If a revoked token is ever
presented again, the ENTIRE family is revoked (theft detection).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.db.models import RefreshToken


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: UUID,
        token_hash: str,
        family_id: UUID | None = None,
        ttl_seconds: int,
        device_fingerprint: str | None,
        device_label: str | None,
        user_agent: str | None,
        ip: str | None,
        aal: str,
    ) -> RefreshToken:
        row = RefreshToken(
            id=uuid4(),
            user_id=user_id,
            family_id=family_id or uuid4(),
            token_hash=token_hash,
            device_fingerprint=device_fingerprint,
            device_label=device_label,
            user_agent=user_agent,
            ip_address=ip,
            aal=aal,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def revoke(
        self,
        token_id: UUID,
        *,
        reason: str,
        replaced_by_id: UUID | None = None,
    ) -> None:
        await self._s.execute(
            update(RefreshToken)
            .where(RefreshToken.id == token_id, RefreshToken.revoked_at.is_(None))
            .values(
                revoked_at=datetime.now(timezone.utc),
                revoked_reason=reason,
                replaced_by_id=replaced_by_id,
            )
        )

    async def revoke_family(self, family_id: UUID, *, reason: str) -> int:
        result = await self._s.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc), revoked_reason=reason)
            .returning(RefreshToken.id)
        )
        return len(result.fetchall())

    async def revoke_all_for_user(self, user_id: UUID, *, reason: str) -> int:
        result = await self._s.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc), revoked_reason=reason)
            .returning(RefreshToken.id)
        )
        return len(result.fetchall())
