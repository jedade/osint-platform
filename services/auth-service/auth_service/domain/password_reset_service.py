"""Password reset orchestration.

Always returns 200 from the request endpoint, regardless of whether the email
exists (anti-enumeration). The actual side effect (email sent or not) is
hidden from the client.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from osint_common.crypto import random_token, sha256_hex
from osint_common.errors import AuthenticationError, ValidationError
from osint_common.events import EventEnvelope, EventType
from osint_common.validators.password import PasswordPolicy, check_password

from auth_service.config import Settings
from auth_service.domain.hibp_breach_checker import HIBPBreachChecker
from auth_service.domain.password_service import PasswordService
from auth_service.domain.session_service import SessionService
from auth_service.repositories.credentials import CredentialsRepository
from auth_service.repositories.outbox import OutboxRepository
from auth_service.repositories.password_resets import PasswordResetRepository


@dataclass(slots=True)
class PasswordResetService:
    settings: Settings
    creds_repo: CredentialsRepository
    reset_repo: PasswordResetRepository
    outbox_repo: OutboxRepository
    pwd_service: PasswordService
    session_service: SessionService
    breach_checker: HIBPBreachChecker

    async def request_reset(
        self,
        *,
        email: str,
        ip: str | None,
        user_agent: str | None,
    ) -> str | None:
        """Return the raw token IF a reset was created, else None.

        The API endpoint ALWAYS returns 200 regardless of the result; the token
        (when present) is what the email sender needs.
        """
        creds = await self.creds_repo.get_by_email(email.lower().strip())
        if creds is None or creds.email_verified_at is None:
            return None
        raw = random_token(32)
        await self.reset_repo.create(
            user_id=creds.user_id,
            token_hash=sha256_hex(raw),
            ttl_seconds=3600,
            ip=ip,
            user_agent=user_agent,
        )
        return raw

    async def confirm_reset(
        self,
        *,
        token: str,
        new_password: str,
    ) -> None:
        row = await self.reset_repo.get_by_hash(sha256_hex(token))
        if row is None or row.used_at is not None:
            raise AuthenticationError("invalid or used reset token")
        if row.expires_at < datetime.now(timezone.utc):
            raise AuthenticationError("reset token expired")

        creds = await self.creds_repo.get_by_user_id(row.user_id)
        if creds is None:
            raise AuthenticationError("invalid reset token")

        # Re-validate the new password
        result = await check_password(
            new_password,
            email=creds.email,
            policy=PasswordPolicy(check_breaches=self.settings.HIBP_API_ENABLED),
            breach_checker=self.breach_checker if self.settings.HIBP_API_ENABLED else None,
        )
        if not result.ok:
            raise ValidationError(
                result.message or "password rejected",
                details={"code": result.error_code or "WEAK_PASSWORD"},
            )

        # Hash + persist
        new_hash = self.pwd_service.hash(new_password)
        await self.creds_repo.set_password(row.user_id, password_hash=new_hash)
        await self.reset_repo.consume(row.id)

        # Force log-out everywhere (sessions + refresh tokens)
        await self.session_service.revoke_all_for_user(
            row.user_id, reason="password_changed"
        )

        await self.outbox_repo.append(
            EventEnvelope(
                event_type=EventType.USER_PASSWORD_CHANGED,
                producer_service=self.settings.SERVICE_NAME,
                aggregate_type="user",
                aggregate_id=str(row.user_id),
                payload={"via": "reset_token"},
            )
        )
