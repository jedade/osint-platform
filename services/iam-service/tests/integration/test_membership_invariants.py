"""Integration: 'last owner' invariant — cannot demote / remove the only owner."""

from __future__ import annotations

from uuid import uuid4

import pytest
from iam_service.config import get_settings
from iam_service.db.session import SessionFactory
from iam_service.domain.audit_service import AuditService
from iam_service.domain.membership_service import MembershipService
from iam_service.domain.user_provisioning import UserProvisioningService
from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.processed_events import ProcessedEventRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository

from osint_common.errors import BusinessRuleError

pytestmark = pytest.mark.integration


async def _provision_org_with_owner() -> tuple[str, str]:
    """Helper: provision a user via the event handler, return (user_id, org_id) as strings."""
    user_id = uuid4()
    async with SessionFactory() as session:
        svc = UserProvisioningService(
            settings=get_settings(),
            users=UserRepository(session),
            orgs=OrganizationRepository(session),
            roles=RoleRepository(session),
            memberships=MembershipRepository(session),
            processed=ProcessedEventRepository(session),
            audit=AuditService(AuditLogRepository(session)),
        )
        await svc.handle_user_registered(
            event_id=uuid4(),
            user_id=user_id,
            email="owner@example.com",
            full_name="Owner",
            organization_name="Org1",
        )
        await session.commit()
        membership = await MembershipRepository(session).list_orgs_for_user(user_id)
        org = membership[0][0]
    return str(user_id), str(org.id)


async def test_cannot_remove_last_owner() -> None:
    user_str, org_str = await _provision_org_with_owner()

    async with SessionFactory() as session:
        svc = MembershipService(
            memberships=MembershipRepository(session),
            roles=RoleRepository(session),
            audit=AuditService(AuditLogRepository(session)),
        )
        from uuid import UUID

        with pytest.raises(BusinessRuleError, match="last owner"):
            await svc.remove(
                organization_id=UUID(org_str),
                user_id=UUID(user_str),
                actor_user_id=UUID(user_str),
                ip=None,
                user_agent=None,
            )


async def test_cannot_demote_last_owner() -> None:
    user_str, org_str = await _provision_org_with_owner()

    async with SessionFactory() as session:
        roles = RoleRepository(session)
        member_role = await roles.get_system_by_slug("member")
        assert member_role is not None

        svc = MembershipService(
            memberships=MembershipRepository(session),
            roles=roles,
            audit=AuditService(AuditLogRepository(session)),
        )
        from uuid import UUID

        with pytest.raises(BusinessRuleError, match="last owner"):
            await svc.assign_role(
                organization_id=UUID(org_str),
                user_id=UUID(user_str),
                new_role_id=member_role.id,
                actor_user_id=UUID(user_str),
                ip=None,
                user_agent=None,
            )
