"""JWT signing key storage (ASVS V11.1 rotation)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.db.models import JWTKey


class JWTKeyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_active(self) -> JWTKey | None:
        """The currently-signing key (only one active at a time)."""
        stmt = (
            select(JWTKey)
            .where(JWTKey.is_active.is_(True))
            .order_by(JWTKey.activated_at.desc())
            .limit(1)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def get_by_kid(self, kid: str) -> JWTKey | None:
        stmt = select(JWTKey).where(JWTKey.kid == kid)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def list_valid(self) -> list[JWTKey]:
        """All keys still usable for validation (active OR not yet expired)."""
        now = datetime.now(timezone.utc)
        stmt = select(JWTKey).where(JWTKey.expires_at > now)
        return list((await self._s.execute(stmt)).scalars().all())

    async def insert(self, key: JWTKey) -> JWTKey:
        self._s.add(key)
        await self._s.flush()
        return key

    async def deactivate_others(self, except_kid: str) -> None:
        await self._s.execute(
            update(JWTKey)
            .where(JWTKey.is_active.is_(True), JWTKey.kid != except_kid)
            .values(is_active=False, rotated_at=datetime.now(timezone.utc))
        )
