"""Users CRUD."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, user_id: UUID) -> User | None:
        return await self._s.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: UUID,
        email: str,
        full_name: str,
        is_platform_admin: bool = False,
    ) -> User:
        row = User(
            id=user_id,
            email=email,
            full_name=full_name,
            is_platform_admin=is_platform_admin,
            status="active",
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def update_profile(
        self,
        user_id: UUID,
        *,
        full_name: str | None = None,
        avatar_url: str | None = None,
        phone: str | None = None,
        locale: str | None = None,
        timezone_name: str | None = None,
    ) -> User | None:
        row = await self.get(user_id)
        if row is None:
            return None
        if full_name is not None:
            row.full_name = full_name
        if avatar_url is not None:
            row.avatar_url = avatar_url
        if phone is not None:
            row.phone = phone
        if locale is not None:
            row.locale = locale
        if timezone_name is not None:
            row.timezone = timezone_name
        return row

    async def touch_last_active(self, user_id: UUID) -> None:
        row = await self.get(user_id)
        if row is not None:
            row.last_active_at = datetime.now(timezone.utc)

    async def soft_delete(self, user_id: UUID) -> None:
        row = await self.get(user_id)
        if row is None:
            return
        row.status = "deleted"
        row.deleted_at = datetime.now(timezone.utc)

    async def hard_delete(self, user_id: UUID) -> None:
        """Irreversible — only used by the unverified-account janitor.

        For self-service deletion (RGPD) use `soft_delete` then let the
        deletion_worker purge after the grace period.
        """
        from sqlalchemy import delete as _delete
        await self._s.execute(_delete(User).where(User.id == user_id))
