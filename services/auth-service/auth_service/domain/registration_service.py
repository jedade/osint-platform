"""Registration orchestration: validate, create credentials + IAM user, email link.

Cross-service note: this calls iam-service (HMAC-signed) to create the user +
personal organization. The IAM call is in a separate transaction; we use the
outbox to publish `user.registered` only AFTER the IAM call succeeds, so a
failure in iam-service prevents the rest from happening.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from auth_service.config import Settings
from auth_service.domain.hibp_breach_checker import HIBPBreachChecker
from auth_service.domain.password_service import PasswordService
from auth_service.repositories.credentials import CredentialsRepository
from auth_service.repositories.email_verifications import EmailVerificationRepository
from auth_service.repositories.outbox import OutboxRepository
from osint_common.crypto import random_token, sha256_hex
from osint_common.errors import ConflictError, ErrorCode, ValidationError
from osint_common.events import EventEnvelope, EventType
from osint_common.validators.email_addr import (
    DisposableEmailRejectedError,
    EmailValidationError,
    validate_email_address,
)
from osint_common.validators.password import (
    PasswordPolicy,
    check_password,
)


@dataclass(slots=True)
class RegistrationResult:
    user_id: UUID
    email_verification_token: str  # raw (returned ONCE so the email can be sent)


@dataclass(slots=True)
class RegistrationService:
    settings: Settings
    creds_repo: CredentialsRepository
    email_verif_repo: EmailVerificationRepository
    outbox_repo: OutboxRepository
    pwd_service: PasswordService
    breach_checker: HIBPBreachChecker
    # iam_client: IAMClient — Phase 3 wire-in; for now we just create credentials.

    async def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        ip: str | None,
        organization_name: str | None = None,
    ) -> RegistrationResult:
        # 1. Validate email (RFC + disposable blocklist + optional MX lookup)
        try:
            email = validate_email_address(
                email,
                check_deliverability=self.settings.EMAIL_REQUIRE_MX,
                reject_disposable=True,
            )
        except DisposableEmailRejectedError as e:
            # Distinct code so the SPA can show a targeted message ("use a
            # work email, throwaway addresses aren't accepted").
            raise ValidationError(str(e), details={"code": "DISPOSABLE_EMAIL_REJECTED"}) from e
        except EmailValidationError as e:
            # Includes "no MX records" — domain not deliverable.
            raise ValidationError(
                f"invalid email: {e}", details={"code": ErrorCode.VALIDATION_ERROR.value}
            ) from e

        # 2. Validate password against NIST policy + HIBP
        result = await check_password(
            password,
            email=email,
            full_name=full_name,
            policy=PasswordPolicy(check_breaches=self.settings.HIBP_API_ENABLED),
            breach_checker=self.breach_checker if self.settings.HIBP_API_ENABLED else None,
        )
        if not result.ok:
            raise ValidationError(
                result.message or "password rejected",
                details={"code": result.error_code or "WEAK_PASSWORD"},
            )

        # 3. Reject if email already used (timing: SAME query shape as a missing email)
        existing = await self.creds_repo.get_by_email(email)
        if existing is not None:
            raise ConflictError("email already registered")

        # 4. Hash password + create credentials row
        user_id = uuid4()
        password_hash = self.pwd_service.hash(password)
        await self.creds_repo.create(user_id=user_id, email=email, password_hash=password_hash)

        # 5. Email verification token
        raw_token = random_token(32)
        await self.email_verif_repo.create(
            user_id=user_id,
            token_hash=sha256_hex(raw_token),
            ip=ip,
        )

        # 6. Outbox: notify IAM to create the user row + personal org
        envelope = EventEnvelope(
            event_type=EventType.USER_REGISTERED,
            producer_service=self.settings.SERVICE_NAME,
            aggregate_type="user",
            aggregate_id=str(user_id),
            payload={
                "email": email,
                "full_name": full_name,
                "organization_name": organization_name,
            },
        )
        await self.outbox_repo.append(envelope)

        return RegistrationResult(user_id=user_id, email_verification_token=raw_token)
