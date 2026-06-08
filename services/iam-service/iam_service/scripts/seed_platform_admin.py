"""Bootstrap a platform admin user.

This script is meant for first-time setup ONLY. It creates the user row in
iam_db with `is_platform_admin=True`. The corresponding credentials row in
auth_db must be created separately (the standard /auth/register flow can be
used; you'd then run this script with the user's UUID to elevate them).

Reads:
- PLATFORM_ADMIN_EMAIL (required)
- PLATFORM_ADMIN_FULL_NAME (optional, default "Platform Administrator")
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

import structlog

from iam_service.config import get_settings
from iam_service.db.session import SessionFactory
from iam_service.domain.audit_service import AuditService
from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.users import UserRepository

logger = structlog.get_logger(__name__)


async def run() -> None:
    settings = get_settings()
    if not settings.PLATFORM_ADMIN_EMAIL:
        raise SystemExit(
            "PLATFORM_ADMIN_EMAIL env var is required for this seed."
        )

    async with SessionFactory() as session:
        users = UserRepository(session)
        audit = AuditService(AuditLogRepository(session))

        existing = await users.get_by_email(settings.PLATFORM_ADMIN_EMAIL)
        if existing is not None:
            if existing.is_platform_admin:
                print(f"✓ platform admin already provisioned: {existing.email}")
                return
            existing.is_platform_admin = True
            await audit.record(
                action="user.promoted_platform_admin",
                organization_id=None,
                actor_user_id=None,
                actor_type="system",
                target_type="user",
                target_id=str(existing.id),
                metadata={"via": "seed_platform_admin.py"},
                severity="critical",
            )
        else:
            user = await users.create(
                user_id=uuid4(),
                email=settings.PLATFORM_ADMIN_EMAIL,
                full_name=settings.PLATFORM_ADMIN_FULL_NAME,
                is_platform_admin=True,
            )
            await audit.record(
                action="user.platform_admin_bootstrap",
                organization_id=None,
                actor_user_id=None,
                actor_type="system",
                target_type="user",
                target_id=str(user.id),
                metadata={"email_domain": settings.PLATFORM_ADMIN_EMAIL.split("@", 1)[1]},
                severity="critical",
            )
        await session.commit()
    print(f"✓ platform admin user seeded: {settings.PLATFORM_ADMIN_EMAIL}")


if __name__ == "__main__":
    asyncio.run(run())
