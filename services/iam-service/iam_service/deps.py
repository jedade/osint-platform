"""FastAPI DI providers + auth context propagation.

`AuthContext` is built from headers set by the api-gateway after JWT
validation. In Phase 3 we trust those headers because they come over the
internal `app` Docker network; the HMAC-protected `/internal/*` endpoints are
the alternative entry point for direct service-to-service calls.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from osint_common.auth.context import AAL, AuthContext

from iam_service.config import Settings, get_settings
from iam_service.db.session import get_session
from iam_service.domain.audit_service import AuditService
from iam_service.domain.invitation_service import InvitationService
from iam_service.domain.membership_service import MembershipService
from iam_service.domain.organization_service import OrganizationService
from iam_service.domain.policy_signing_service import PolicySigningService
from iam_service.domain.rbac_service import RBACService
from iam_service.email.sender import EmailSender
from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.invitations import InvitationRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.outbox import OutboxRepository
from iam_service.repositories.permissions import PermissionRepository
from iam_service.repositories.policy_signing import PolicySigningRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository

SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


RedisDep = Annotated[Redis, Depends(get_redis)]


def get_email_sender(request: Request) -> EmailSender:
    return request.app.state.email_sender


# ---------------------------------------------------------------------------
# Repositories
# ---------------------------------------------------------------------------
def get_users_repo(s: SessionDep) -> UserRepository:
    return UserRepository(s)


def get_orgs_repo(s: SessionDep) -> OrganizationRepository:
    return OrganizationRepository(s)


def get_perms_repo(s: SessionDep) -> PermissionRepository:
    return PermissionRepository(s)


def get_roles_repo(s: SessionDep) -> RoleRepository:
    return RoleRepository(s)


def get_memberships_repo(s: SessionDep) -> MembershipRepository:
    return MembershipRepository(s)


def get_outbox_repo(s: SessionDep) -> OutboxRepository:
    return OutboxRepository(s)


def get_invitations_repo(s: SessionDep) -> InvitationRepository:
    return InvitationRepository(s)


def get_audit_repo(s: SessionDep) -> AuditLogRepository:
    return AuditLogRepository(s)


# ---------------------------------------------------------------------------
# Domain services
# ---------------------------------------------------------------------------
def get_audit_service(
    repo: Annotated[AuditLogRepository, Depends(get_audit_repo)],
) -> AuditService:
    return AuditService(repo=repo)


def get_organization_service(
    orgs: Annotated[OrganizationRepository, Depends(get_orgs_repo)],
    audit: Annotated[AuditService, Depends(get_audit_service)],
) -> OrganizationService:
    return OrganizationService(orgs=orgs, audit=audit)


def get_membership_service(
    memberships: Annotated[MembershipRepository, Depends(get_memberships_repo)],
    roles: Annotated[RoleRepository, Depends(get_roles_repo)],
    audit: Annotated[AuditService, Depends(get_audit_service)],
) -> MembershipService:
    return MembershipService(memberships=memberships, roles=roles, audit=audit)


def get_invitation_service(
    settings: SettingsDep,
    invitations: Annotated[InvitationRepository, Depends(get_invitations_repo)],
    memberships: Annotated[MembershipRepository, Depends(get_memberships_repo)],
    roles: Annotated[RoleRepository, Depends(get_roles_repo)],
    audit: Annotated[AuditService, Depends(get_audit_service)],
) -> InvitationService:
    return InvitationService(
        settings=settings, invitations=invitations,
        memberships=memberships, roles=roles, audit=audit,
    )


def get_rbac_service(
    memberships: Annotated[MembershipRepository, Depends(get_memberships_repo)],
    redis: RedisDep,
) -> RBACService:
    return RBACService(memberships=memberships, redis=redis)


def get_policy_signing_repo(s: SessionDep) -> PolicySigningRepository:
    return PolicySigningRepository(s)


def get_policy_signing_service(
    settings: SettingsDep,
    organizations: Annotated[OrganizationRepository, Depends(get_orgs_repo)],
    memberships: Annotated[MembershipRepository, Depends(get_memberships_repo)],
    roles: Annotated[RoleRepository, Depends(get_roles_repo)],
    users: Annotated[UserRepository, Depends(get_users_repo)],
    challenges: Annotated[PolicySigningRepository, Depends(get_policy_signing_repo)],
    audit: Annotated[AuditService, Depends(get_audit_service)],
) -> PolicySigningService:
    return PolicySigningService(
        settings=settings,
        organizations=organizations,
        memberships=memberships,
        roles=roles,
        users=users,
        challenges=challenges,
        audit=audit,
    )


# ---------------------------------------------------------------------------
# Auth context — built from trusted headers set by api-gateway
# ---------------------------------------------------------------------------
async def auth_context(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    x_user_email: Annotated[str | None, Header(alias="X-User-Email")] = None,
    x_is_platform_admin: Annotated[str, Header(alias="X-Platform-Admin")] = "false",
    x_active_org_id: Annotated[str | None, Header(alias="X-Active-Org-Id")] = None,
    x_org_role: Annotated[str | None, Header(alias="X-Org-Role")] = None,
    x_permissions: Annotated[str | None, Header(alias="X-Permissions")] = None,
    x_aal: Annotated[str, Header(alias="X-AAL")] = "AAL1",
    x_session_id: Annotated[str | None, Header(alias="X-Session-Id")] = None,
    x_jti: Annotated[str | None, Header(alias="X-Jti")] = None,
    x_issued_at: Annotated[str | None, Header(alias="X-Issued-At")] = None,
    x_expires_at: Annotated[str | None, Header(alias="X-Expires-At")] = None,
) -> AuthContext:
    if not x_user_id or not x_user_email or not x_session_id or not x_jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing auth headers")

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    # `iat` (issued_at) is the access-token mint time. Use it as a proxy for
    # "last full auth" — access tokens are short-lived (15 min), so if the
    # MFA was older than the access token, the refresh path would have
    # re-validated AAL2 anyway. Good enough for NIST §7.2 (12h reauth budget),
    # pessimistic but safe. A dedicated `auth_time` claim could replace this.
    issued_at = (
        datetime.fromtimestamp(int(x_issued_at), tz=timezone.utc)
        if x_issued_at else now
    )
    expires_at = (
        datetime.fromtimestamp(int(x_expires_at), tz=timezone.utc)
        if x_expires_at else now
    )
    return AuthContext(
        user_id=UUID(x_user_id),
        email=x_user_email,
        email_verified=True,  # gateway only forwards verified users
        is_platform_admin=x_is_platform_admin.lower() == "true",
        active_org_id=UUID(x_active_org_id) if x_active_org_id else None,
        org_role=x_org_role,
        permissions=frozenset((x_permissions or "").split(",")) - {""},
        aal=AAL(x_aal),
        session_id=UUID(x_session_id),
        jti=UUID(x_jti),
        issued_at=issued_at,
        expires_at=expires_at,
        last_full_auth_at=issued_at,
    )


AuthCtxDep = Annotated[AuthContext, Depends(auth_context)]


# ---------------------------------------------------------------------------
# Policy gate — used by every sensitive endpoint in iam-service AND by the
# future osint-orchestrator. Composes `assert_policy_signed` after fetching
# the active org from the DB. Centralised here so route handlers stay declarative:
#     async def my_route(ctx: PolicyCompliantCtxDep, ...):
#         # if we get here, the org has signed the current charter version.
# ---------------------------------------------------------------------------
async def require_policy_signed(
    ctx: AuthCtxDep,
    orgs: Annotated[OrganizationRepository, Depends(get_orgs_repo)],
) -> AuthContext:
    # Platform admins (super-admin) bypass — they may need to step into orgs
    # to investigate without re-signing every charter.
    if ctx.is_platform_admin:
        return ctx
    if ctx.active_org_id is None:
        # Endpoints that don't operate on an org won't depend on this gate.
        return ctx
    org = await orgs.get(ctx.active_org_id)
    if org is None or org.deleted_at is not None:
        from osint_common.errors import NotFoundError
        raise NotFoundError("organization")
    from osint_common.authz import assert_policy_signed
    from iam_service.domain.policy_versions import CURRENT_POLICY_VERSION
    signed = org.policy_signed_at is not None
    needs_resign = signed and (org.policy_version != CURRENT_POLICY_VERSION)
    assert_policy_signed(
        signed=signed,
        needs_resign=needs_resign,
        current_version=CURRENT_POLICY_VERSION,
        signed_version=org.policy_version,
    )
    return ctx


PolicyCompliantCtxDep = Annotated[AuthContext, Depends(require_policy_signed)]


# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------
def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "0.0.0.0"


def user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")
