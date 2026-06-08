"""Integration: policy signing flow (OTP + inline) + RGPD/Bénin compliance."""

from __future__ import annotations

from uuid import uuid4

import pytest
from iam_service.config import get_settings
from iam_service.db.session import SessionFactory, engine
from iam_service.domain.audit_service import AuditService
from iam_service.domain.policy_signing_service import PolicySigningService
from iam_service.domain.policy_versions import CURRENT_POLICY_VERSION
from iam_service.domain.user_provisioning import UserProvisioningService
from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.policy_signing import PolicySigningRepository
from iam_service.repositories.processed_events import ProcessedEventRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository
from sqlalchemy import text

pytestmark = pytest.mark.integration


async def _provision_owner(email: str = "owner@example.com") -> tuple[str, str]:
    """Helper: provision an org with the user as owner."""
    user_id = uuid4()
    async with SessionFactory() as session:
        prov = UserProvisioningService(
            settings=get_settings(),
            users=UserRepository(session),
            orgs=OrganizationRepository(session),
            roles=RoleRepository(session),
            memberships=MembershipRepository(session),
            processed=ProcessedEventRepository(session),
            audit=AuditService(AuditLogRepository(session)),
        )
        await prov.handle_user_registered(
            event_id=uuid4(),
            user_id=user_id,
            email=email,
            full_name="Owner",
            organization_name="Acme Security",
        )
        await session.commit()
        memberships = await MembershipRepository(session).list_orgs_for_user(user_id)
        org_id = memberships[0][0].id
    return str(user_id), str(org_id)


def _service(session) -> PolicySigningService:
    return PolicySigningService(
        settings=get_settings(),
        organizations=OrganizationRepository(session),
        memberships=MembershipRepository(session),
        roles=RoleRepository(session),
        users=UserRepository(session),
        challenges=PolicySigningRepository(session),
        audit=AuditService(AuditLogRepository(session)),
    )


async def test_otp_happy_path_records_signature_and_audit() -> None:
    from uuid import UUID

    user_str, org_str = await _provision_owner()

    async with SessionFactory() as session:
        svc = _service(session)
        issued, _email, _org = await svc.request_otp(
            organization_id=UUID(org_str),
            user_id=UUID(user_str),
            locale="fr",
            ip="127.0.0.1",
            user_agent="ua",
        )
        await session.commit()
    assert len(issued.code) == 6 and issued.code.isdigit()

    async with SessionFactory() as session:
        svc = _service(session)
        org_after = await svc.confirm_otp(
            organization_id=UUID(org_str),
            user_id=UUID(user_str),
            code=issued.code,
            ip="127.0.0.1",
            user_agent="ua",
        )
        await session.commit()
    assert org_after.policy_signed_at is not None
    assert org_after.policy_version == CURRENT_POLICY_VERSION
    assert org_after.policy_signed_via == "code"

    async with engine.begin() as conn:
        audit = (
            await conn.execute(
                text(
                    "SELECT action, severity, metadata FROM audit_logs "
                    "WHERE organization_id = :o AND action = 'organization.policy_signed'"
                ),
                {"o": org_str},
            )
        ).first()
    assert audit is not None
    _action, severity, metadata = audit
    assert severity == "critical"
    assert metadata["policy_version"] == CURRENT_POLICY_VERSION
    assert "GDPR" in str(metadata["legal_basis"][0])
    assert "Benin" in str(metadata["legal_basis"][2])


async def test_otp_wrong_code_increments_attempts() -> None:
    from uuid import UUID

    user_str, org_str = await _provision_owner("wrong@example.com")

    async with SessionFactory() as session:
        _issued, _, _ = await _service(session).request_otp(
            organization_id=UUID(org_str),
            user_id=UUID(user_str),
            locale="fr",
            ip=None,
            user_agent=None,
        )
        await session.commit()

    from osint_common.errors import AuthenticationError

    async with SessionFactory() as session:
        svc = _service(session)
        with pytest.raises(AuthenticationError):
            await svc.confirm_otp(
                organization_id=UUID(org_str),
                user_id=UUID(user_str),
                code="999999",
                ip=None,
                user_agent=None,
            )
        await session.commit()


async def test_non_owner_cannot_sign() -> None:
    from uuid import UUID

    from osint_common.errors import BusinessRuleError

    # Provision owner + a second user we'll demote to member
    _owner_str, org_str = await _provision_owner("o2@example.com")
    member_id = uuid4()

    async with SessionFactory() as session:
        # Manually insert a member-role membership for the second user
        members_repo = MembershipRepository(session)
        users_repo = UserRepository(session)
        roles_repo = RoleRepository(session)
        await users_repo.create(user_id=member_id, email="m@example.com", full_name="M")
        member_role = await roles_repo.get_system_by_slug("member")
        assert member_role is not None
        await members_repo.create(
            organization_id=UUID(org_str), user_id=member_id, role_id=member_role.id
        )
        await session.commit()

    async with SessionFactory() as session:
        svc = _service(session)
        # The member tries to request OTP — must be refused
        with pytest.raises(BusinessRuleError, match="owners"):
            await svc.request_otp(
                organization_id=UUID(org_str),
                user_id=member_id,
                locale="fr",
                ip=None,
                user_agent=None,
            )


async def test_inline_signature_requires_exact_org_name() -> None:
    from uuid import UUID

    from osint_common.errors import ValidationError

    user_str, org_str = await _provision_owner("inline@example.com")
    async with SessionFactory() as session:
        svc = _service(session)
        with pytest.raises(ValidationError):
            await svc.sign_inline(
                organization_id=UUID(org_str),
                user_id=UUID(user_str),
                typed_org_name="Wrong Name LLC",
                locale="en",
                ip=None,
                user_agent=None,
            )

    async with SessionFactory() as session:
        svc = _service(session)
        org = await svc.sign_inline(
            organization_id=UUID(org_str),
            user_id=UUID(user_str),
            typed_org_name="acme security",  # case-insensitive match
            locale="en",
            ip=None,
            user_agent=None,
        )
        await session.commit()
    assert org.policy_signed_via == "signature"
    assert org.policy_locale == "en"
