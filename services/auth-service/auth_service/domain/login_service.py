"""Login orchestration.

Security:
- Same error for "user not found" and "wrong password" (anti-enumeration).
- Timing-stable: we hash a dummy when the user is missing to keep the response
  time comparable.
- Lockout per NIST §5.2.2 progressive schedule.
- Outbox events on success/failure for the audit pipeline.

Returns a `LoginOutcome` describing what the API should do next:
- `LoginOutcomeSuccess` — issue tokens (AAL1, no MFA enabled).
- `LoginOutcomeMFARequired` — return 202 with mfa_token.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from auth_service.config import Settings
from auth_service.db.models import Credentials
from auth_service.domain.lockout_service import LockoutService
from auth_service.domain.mfa_service import MFAIssued, MFAService
from auth_service.domain.password_service import PasswordService
from auth_service.repositories.credentials import CredentialsRepository
from auth_service.repositories.login_attempts import LoginAttemptRepository
from auth_service.repositories.outbox import OutboxRepository
from osint_common.auth.context import AAL
from osint_common.errors import AuthenticationError
from osint_common.events import EventEnvelope, EventType


@dataclass(slots=True)
class LoginOutcomeSuccess:
    user_id: UUID
    email: str
    aal: AAL


@dataclass(slots=True)
class LoginOutcomeMFARequired:
    user_id: UUID
    email: str
    challenge: MFAIssued


LoginOutcome = LoginOutcomeSuccess | LoginOutcomeMFARequired


@dataclass(slots=True)
class LoginService:
    settings: Settings
    creds_repo: CredentialsRepository
    login_repo: LoginAttemptRepository
    outbox_repo: OutboxRepository
    pwd_service: PasswordService
    lockout_service: LockoutService
    mfa_service: MFAService

    async def login(
        self,
        *,
        email: str,
        password: str,
        ip: str,
        user_agent: str | None,
    ) -> LoginOutcome:
        email_norm = email.lower().strip()
        creds = await self.creds_repo.get_by_email(email_norm)

        # 1. Account state checks (always perform a hash to keep timing flat)
        if creds is None:
            self.pwd_service.verify(password, stored_hash=None)
            await self.login_repo.log(
                email=email_norm,
                success=False,
                ip=ip,
                user_agent=user_agent,
                failure_reason="unknown_user",
                aal_attempted="AAL1",
            )
            raise AuthenticationError  # generic message

        if creds.is_locked and (
            creds.locked_until is None or creds.locked_until > datetime.now(UTC)
        ):
            await self.login_repo.log(
                email=email_norm,
                success=False,
                ip=ip,
                user_agent=user_agent,
                failure_reason="account_locked",
                aal_attempted="AAL1",
            )
            raise AuthenticationError

        if creds.email_verified_at is None:
            await self.login_repo.log(
                email=email_norm,
                success=False,
                ip=ip,
                user_agent=user_agent,
                failure_reason="email_not_verified",
                aal_attempted="AAL1",
            )
            raise AuthenticationError("email not verified")

        # 2. Password check (timing-safe inside passlib)
        if not self.pwd_service.verify(password, stored_hash=creds.password_hash):
            decision = self.lockout_service.decide_after_failure(creds)
            await self.creds_repo.record_failed_attempt(
                creds.user_id,
                lock_for_minutes=decision.lock_for_minutes,
                reason=decision.reason,
            )
            await self.login_repo.log(
                email=email_norm,
                success=False,
                ip=ip,
                user_agent=user_agent,
                failure_reason="wrong_password",
                aal_attempted="AAL1",
            )
            await self._emit(
                EventType.AUTH_LOGIN_FAILED,
                str(creds.user_id),
                email=email_norm,
                reason="wrong_password",
            )
            raise AuthenticationError

        # 3. Password OK. Reset failed counter & decide AAL path.
        # MFA is required when EITHER:
        #   • the user has explicitly enabled it (TOTP / OTP setup), OR
        #   • the platform-wide `FEATURE_MFA_REQUIRED_FOR_ALL` flag is on
        #     (default in this product → AAL2 by default per NIST 800-63B-4).
        # The route handler is responsible for sending the email containing
        # the plaintext code returned in `MFAIssued`.
        if creds.mfa_enabled or self.settings.FEATURE_MFA_REQUIRED_FOR_ALL:
            issued = await self.mfa_service.issue(
                user_id=creds.user_id,
                purpose="login",
                ip=ip,
                user_agent=user_agent,
            )
            await self._emit(
                EventType.AUTH_LOGIN_SUCCEEDED,
                str(creds.user_id),
                email=email_norm,
                step="password_ok_mfa_required",
            )
            return LoginOutcomeMFARequired(
                user_id=creds.user_id, email=email_norm, challenge=issued
            )

        # No MFA enforcement and the user hasn't enabled it: AAL1 only.
        await self.creds_repo.record_successful_login(
            creds.user_id,
            ip=ip,
            user_agent=user_agent,
            aal="AAL1",
            is_full_auth=True,
        )
        await self.login_repo.log(
            email=email_norm,
            success=True,
            ip=ip,
            user_agent=user_agent,
            failure_reason=None,
            aal_attempted="AAL1",
        )
        await self._emit(
            EventType.AUTH_LOGIN_SUCCEEDED, str(creds.user_id), email=email_norm, aal="AAL1"
        )
        return LoginOutcomeSuccess(user_id=creds.user_id, email=email_norm, aal=AAL.AAL1)

    async def confirm_mfa(
        self,
        *,
        user_id: UUID,
        ip: str,
        user_agent: str | None,
    ) -> Credentials:
        """Called after MFAService.verify(). Updates last_login + counters."""
        creds = await self.creds_repo.get_by_user_id(user_id)
        if creds is None:
            raise AuthenticationError
        await self.creds_repo.record_successful_login(
            user_id, ip=ip, user_agent=user_agent, aal="AAL2", is_full_auth=True
        )
        await self.login_repo.log(
            email=creds.email,
            success=True,
            ip=ip,
            user_agent=user_agent,
            failure_reason=None,
            aal_attempted="AAL2",
        )
        await self._emit(EventType.AUTH_MFA_SUCCEEDED, str(user_id), email=creds.email)
        return creds

    async def _emit(self, event: EventType, aggregate_id: str, **payload) -> None:
        await self.outbox_repo.append(
            EventEnvelope(
                event_type=event,
                producer_service=self.settings.SERVICE_NAME,
                aggregate_type="user",
                aggregate_id=aggregate_id,
                payload=payload,
            )
        )
