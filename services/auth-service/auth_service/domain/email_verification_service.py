"""Email-verification token verification."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from osint_common.crypto import sha256_hex
from osint_common.errors import AuthenticationError
from osint_common.events import EventEnvelope, EventType

from auth_service.config import Settings
from auth_service.repositories.credentials import CredentialsRepository
from auth_service.repositories.email_verifications import EmailVerificationRepository
from auth_service.repositories.outbox import OutboxRepository


@dataclass(slots=True)
class EmailVerificationService:
    settings: Settings
    creds_repo: CredentialsRepository
    verif_repo: EmailVerificationRepository
    outbox_repo: OutboxRepository

    async def verify(self, *, token: str) -> UUID:
        """Mark the user behind `token` as email-verified.

        Returns the verified user_id so the caller can chain a welcome email
        (or any other post-verification side effect) without re-querying.
        """
        row = await self.verif_repo.get_by_hash(sha256_hex(token))
        if row is None or row.used_at is not None:
            raise AuthenticationError("invalid or used token")
        if row.expires_at < datetime.now(timezone.utc):
            raise AuthenticationError("token expired")

        await self.creds_repo.mark_email_verified(row.user_id, at=datetime.now(timezone.utc))
        await self.verif_repo.consume(row.id)
        await self.outbox_repo.append(
            EventEnvelope(
                event_type=EventType.USER_EMAIL_VERIFIED,
                producer_service=self.settings.SERVICE_NAME,
                aggregate_type="user",
                aggregate_id=str(row.user_id),
                payload={},
            )
        )
        return row.user_id
