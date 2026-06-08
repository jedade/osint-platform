"""Append-only login attempt log (ASVS V16, NIST §5.2.2)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service.db.models import LoginAttempt


class LoginAttemptRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def log(
        self,
        *,
        email: str,
        success: bool,
        ip: str,
        user_agent: str | None,
        failure_reason: str | None,
        aal_attempted: str | None,
    ) -> None:
        self._s.add(
            LoginAttempt(
                email=email,
                success=success,
                ip_address=ip,
                user_agent=user_agent,
                failure_reason=failure_reason,
                aal_attempted=aal_attempted,
            )
        )

    async def recent_failures_for_email(self, email: str, *, since_minutes: int) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=since_minutes)
        stmt = (
            select(func.count())
            .select_from(LoginAttempt)
            .where(
                LoginAttempt.email == email,
                LoginAttempt.success.is_(False),
                LoginAttempt.attempted_at >= cutoff,
            )
        )
        return int((await self._s.execute(stmt)).scalar_one())
