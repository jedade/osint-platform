"""Integration: `user.registered` event → user + org + owner membership."""

from __future__ import annotations

from uuid import uuid4

import pytest
from iam_service.db.session import SessionFactory, engine
from iam_service.domain.audit_service import AuditService
from iam_service.domain.user_provisioning import UserProvisioningService
from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.processed_events import ProcessedEventRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository
from sqlalchemy import text

pytestmark = pytest.mark.integration


async def _make_service(session) -> UserProvisioningService:
    from iam_service.config import get_settings

    return UserProvisioningService(
        settings=get_settings(),
        users=UserRepository(session),
        orgs=OrganizationRepository(session),
        roles=RoleRepository(session),
        memberships=MembershipRepository(session),
        processed=ProcessedEventRepository(session),
        audit=AuditService(AuditLogRepository(session)),
    )


async def test_user_registered_provisions_user_org_owner() -> None:
    user_id = uuid4()
    event_id = uuid4()
    async with SessionFactory() as session:
        svc = await _make_service(session)
        await svc.handle_user_registered(
            event_id=event_id,
            user_id=user_id,
            email="newbie@example.com",
            full_name="Newbie User",
            organization_name="Acme Security",
        )
        await session.commit()

    async with engine.begin() as conn:
        user = (
            await conn.execute(
                text("SELECT email, full_name, is_platform_admin FROM users WHERE id = :id"),
                {"id": str(user_id)},
            )
        ).first()
        assert user is not None
        assert user[0] == "newbie@example.com"
        assert user[2] is False

        membership = (
            await conn.execute(
                text("""
                SELECT r.slug
                FROM organization_memberships m
                JOIN roles r ON r.id = m.role_id
                WHERE m.user_id = :uid
            """),
                {"uid": str(user_id)},
            )
        ).first()
        assert membership is not None
        assert membership[0] == "owner"

        audit_entries = (
            await conn.execute(
                text("SELECT action FROM audit_logs WHERE actor_user_id = :uid ORDER BY id"),
                {"uid": str(user_id)},
            )
        ).fetchall()
    actions = [a[0] for a in audit_entries]
    assert "user.registered" in actions
    assert "organization.created" in actions


async def test_user_registered_is_idempotent() -> None:
    """Same event_id replayed must not create a second user / org."""
    user_id = uuid4()
    event_id = uuid4()
    async with SessionFactory() as session:
        svc = await _make_service(session)
        await svc.handle_user_registered(
            event_id=event_id,
            user_id=user_id,
            email="idem@example.com",
            full_name="X",
            organization_name=None,
        )
        await session.commit()

    async with SessionFactory() as session:
        svc = await _make_service(session)
        await svc.handle_user_registered(
            event_id=event_id,
            user_id=user_id,
            email="idem@example.com",
            full_name="X",
            organization_name=None,
        )
        await session.commit()

    async with engine.begin() as conn:
        count = (
            await conn.execute(
                text("SELECT COUNT(*) FROM organization_memberships WHERE user_id = :u"),
                {"u": str(user_id)},
            )
        ).scalar_one()
    assert count == 1
