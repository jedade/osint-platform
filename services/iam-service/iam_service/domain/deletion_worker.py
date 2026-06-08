"""Periodic worker: purge users whose deletion grace has expired.

Runs once per `interval_seconds` (default: every 6 hours). For each user with
`status = 'deleted'` AND `deleted_at + DELETION_GRACE_DAYS < now`, we:

1. Hard-delete the user row (CASCADE drops memberships).
2. Anonymize references in `audit_logs` that point at this user
   (`actor_user_id` set to NULL via the existing ON DELETE SET NULL FK —
   nothing to do explicitly; the hash chain stays intact because action +
   timestamp + previous_hash are unchanged).
3. Emit a `user.purged` event so auth-service can wipe its credentials row,
   sessions, refresh tokens, MFA challenges, etc.
4. Append a `user.purged` audit entry (actor_user_id NULL, actor_type=system)
   so the deletion is preserved in the immutable log.

RGPD Art. 17 + Bénin Art. 391+ — the right to erasure is honored on the
30th day after the user's request. Audit entries themselves are retained
under the legitimate-interest basis (Art. 6.1.f RGPD) for accountability.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from osint_common.events import EventEnvelope, EventType

from iam_service.config import Settings
from iam_service.db.models import User
from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.outbox import OutboxRepository

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class DeletionWorker:
    """Background worker that scans for expired soft-deletes and purges them."""

    settings: Settings
    session_factory: async_sessionmaker
    interval_seconds: int = 6 * 3600  # every 6 hours

    async def run_forever(self) -> None:
        logger.info("deletion_worker_started", interval_seconds=self.interval_seconds)
        while True:
            try:
                purged = await self.run_once()
                if purged > 0:
                    logger.info("deletion_worker_purged", count=purged)
            except asyncio.CancelledError:
                logger.info("deletion_worker_stopping")
                raise
            except Exception as e:  # noqa: BLE001 — loop must survive
                logger.error("deletion_worker_error", error=str(e))
            await asyncio.sleep(self.interval_seconds)

    async def run_once(self) -> int:
        """Single pass. Returns the count of purged users."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.settings.DELETION_GRACE_DAYS)
        purged = 0

        async with self.session_factory() as session:
            try:
                stmt = (
                    select(User.id, User.email, User.full_name)
                    .where(User.status == "deleted", User.deleted_at.is_not(None))
                    .where(User.deleted_at < cutoff)
                    .limit(50)  # batch size — process at most 50 users per tick
                )
                rows = (await session.execute(stmt)).all()
                if not rows:
                    return 0

                audit = AuditLogRepository(session)
                outbox = OutboxRepository(session)

                for user_id, email, full_name in rows:
                    # 1. Audit + outbox event BEFORE the hard-delete so we still
                    #    have the row (some auditors prefer this even though we
                    #    only persist the user_id, never PII like email).
                    await audit.append(
                        organization_id=None,
                        actor_user_id=None,
                        actor_type="system",
                        action="user.purged",
                        target_type="user",
                        target_id=str(user_id),
                        metadata={
                            "via": "deletion_worker",
                            "grace_days": self.settings.DELETION_GRACE_DAYS,
                            "legal_basis": [
                                "GDPR Art. 17 (right to erasure)",
                                "Benin Digital Code Art. 391+",
                            ],
                        },
                        severity="critical",
                    )
                    await outbox.append(
                        EventEnvelope(
                            event_type=EventType.USER_DELETED,
                            producer_service=self.settings.SERVICE_NAME,
                            aggregate_type="user",
                            aggregate_id=str(user_id),
                            payload={"phase": "purge_completed"},
                        )
                    )

                    # 2. Hard-delete the user row. CASCADE removes:
                    #    - organization_memberships (FK ondelete=CASCADE)
                    #    - policy_signing_challenges (FK ondelete=CASCADE)
                    #    audit_logs.actor_user_id has ON DELETE SET NULL, so
                    #    history rows keep their hash chain intact.
                    await session.execute(delete(User).where(User.id == user_id))
                    purged += 1

                await session.commit()
            except Exception:
                await session.rollback()
                raise

        return purged
