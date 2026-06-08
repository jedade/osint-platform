"""Purge credentials + propagate user-deletion for accounts that never confirmed
their email within `UNVERIFIED_TTL_DAYS`.

Motivation:
- Scripted bots hit `/api/v1/auth/register` to inflate the user table without
  ever validating the verification link. Left unchecked the DB bloats and the
  outbound email queue burns budget.
- This script reaps any `credentials` row where `email_verified_at IS NULL`
  AND `created_at < NOW() - UNVERIFIED_TTL_DAYS` (default: 7 days).
- For each reaped credential we also publish a `user.purged_unverified` outbox
  event so iam-service can drop the matching `users` row + `memberships` +
  any auto-created personal organization. The outbox guarantees at-least-once
  delivery even if iam-service is briefly down.

Idempotent: re-running is safe (already-deleted rows are simply skipped).

Run manually:
    uv run python -m auth_service.scripts.purge_unverified

Wire as a daily cron (k8s CronJob in prod, arq scheduled task in dev):
    0 3 * * *   uv run python -m auth_service.scripts.purge_unverified
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import delete, select

from osint_common.events import EventEnvelope, EventType

from auth_service.config import get_settings
from auth_service.db.models import Credentials
from auth_service.db.session import SessionFactory
from auth_service.repositories.outbox import OutboxRepository

logger = structlog.get_logger(__name__)


async def purge_unverified(*, ttl_days: int | None = None) -> int:
    """Returns the number of rows purged. Safe to call as often as you want."""
    settings = get_settings()
    ttl = ttl_days if ttl_days is not None else settings.UNVERIFIED_TTL_DAYS
    cutoff = datetime.now(timezone.utc) - timedelta(days=ttl)

    async with SessionFactory() as session:
        # Find candidates first so we can emit one outbox event per user before
        # the delete cascades. Two-step is fine — the script runs off-peak.
        stmt = select(Credentials).where(
            Credentials.email_verified_at.is_(None),
            Credentials.created_at < cutoff,
        )
        rows = (await session.execute(stmt)).scalars().all()
        if not rows:
            logger.info("purge_unverified_no_candidates", cutoff=cutoff.isoformat())
            return 0

        outbox = OutboxRepository(session)
        for cred in rows:
            await outbox.append(
                EventEnvelope(
                    event_type=EventType.USER_PURGED_UNVERIFIED,
                    producer_service=settings.SERVICE_NAME,
                    aggregate_type="user",
                    aggregate_id=str(cred.user_id),
                    payload={
                        "email": cred.email,
                        "ttl_days": ttl,
                        "registered_at": cred.created_at.isoformat(),
                    },
                )
            )

        # Hard-delete the credential rows. iam-service will drop the matching
        # `users` rows when it consumes the outbox event.
        await session.execute(
            delete(Credentials).where(
                Credentials.id.in_([c.id for c in rows]),
            )
        )
        await session.commit()

        logger.info(
            "purge_unverified_done",
            count=len(rows),
            ttl_days=ttl,
            cutoff=cutoff.isoformat(),
        )
        return len(rows)


def main() -> None:
    asyncio.run(purge_unverified())


if __name__ == "__main__":
    main()
