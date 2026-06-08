"""CRUD on the `credentials` table.

Lookup-by-email is timing-stable: we always issue the same query shape and let
SQL handle the comparison. Callers add a constant-time response delay where
relevant (the login service).
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.db.models import Credentials


class CredentialsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_email(self, email: str) -> Credentials | None:
        stmt = select(Credentials).where(Credentials.email == email)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def get_by_user_id(self, user_id: UUID) -> Credentials | None:
        return await self._s.get(Credentials, user_id)

    async def create(self, *, user_id: UUID, email: str, password_hash: str | None) -> Credentials:
        row = Credentials(
            user_id=user_id,
            email=email,
            password_hash=password_hash,
            password_algorithm="argon2id" if password_hash else None,
            password_changed_at=datetime.utcnow() if password_hash else None,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def mark_email_verified(self, user_id: UUID, *, at: datetime) -> None:
        row = await self._s.get(Credentials, user_id)
        if row is None:
            return
        row.email_verified_at = at

    async def record_successful_login(
        self,
        user_id: UUID,
        *,
        ip: str | None,
        user_agent: str | None,
        aal: str,
        is_full_auth: bool,
    ) -> None:
        row = await self._s.get(Credentials, user_id)
        if row is None:
            return
        now = datetime.utcnow()
        row.failed_attempts = 0
        row.is_locked = False
        row.locked_reason = None
        row.locked_until = None
        row.last_login_at = now
        row.last_login_ip = ip
        row.last_login_user_agent = user_agent
        row.last_aal = aal
        if is_full_auth:
            row.last_full_auth_at = now

    async def record_failed_attempt(
        self,
        user_id: UUID,
        *,
        lock_for_minutes: int | None,
        reason: str,
    ) -> None:
        row = await self._s.get(Credentials, user_id)
        if row is None:
            return
        row.failed_attempts = (row.failed_attempts or 0) + 1
        if lock_for_minutes is not None:
            from datetime import timedelta

            row.is_locked = True
            row.locked_reason = reason
            row.locked_until = datetime.utcnow() + timedelta(minutes=lock_for_minutes)

    async def set_password(
        self,
        user_id: UUID,
        *,
        password_hash: str,
        algorithm: str = "argon2id",
    ) -> None:
        row = await self._s.get(Credentials, user_id)
        if row is None:
            return
        row.password_hash = password_hash
        row.password_algorithm = algorithm
        row.password_changed_at = datetime.utcnow()
        row.must_change_password = False
