"""User profile endpoints with BOPLA-aware DTO selection."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status

from osint_common.auth.context import AAL
from osint_common.authz import (
    assert_aal_sufficient,
    assert_org_member,
    assert_permission,
    assert_recent_full_auth,
)
from osint_common.errors import NotFoundError
from osint_common.events import EventEnvelope, EventType

from iam_service.deps import (
    AuthCtxDep,
    SettingsDep,
    client_ip,
    get_audit_service,
    get_email_sender,
    get_memberships_repo,
    get_orgs_repo,
    get_outbox_repo,
    get_users_repo,
    user_agent,
)
from iam_service.domain.audit_service import AuditService
from iam_service.dtos.user import (
    MeOrgContextDTO,
    MeResponseDTO,
    UserAdminDTO,
    UserPublicDTO,
    UserSelfDTO,
    UserUpdateRequest,
)
from iam_service.domain.policy_versions import CURRENT_POLICY_VERSION
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.email.sender import EmailSender
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.outbox import OutboxRepository
from iam_service.repositories.users import UserRepository

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/me",
    response_model=MeResponseDTO,
    summary="Get my profile + active organization context",
    description="""
Aggregated post-login response: the user's self profile plus the active
organization (name, role, permissions, policy-signed state). The SPA calls
this once after login/MFA and caches the result in its auth store so every
screen has access to `activeOrgId`, the role slug and the permission set
without re-decoding the JWT.

The active org is derived from the gateway-supplied `X-Active-Org-Id` header
(set from JWT claims). If the user has no membership yet (rare edge case
during a stale event-consumer delay), `active_organization` is `null`.
    """,
)
async def me(
    request: Request,
    ctx: AuthCtxDep,
    users: Annotated[UserRepository, Depends(get_users_repo)],
    orgs: Annotated[OrganizationRepository, Depends(get_orgs_repo)],
    memberships: Annotated[MembershipRepository, Depends(get_memberships_repo)],
) -> MeResponseDTO:
    user = await users.get(ctx.user_id)
    if user is None:
        raise NotFoundError("user")
    await users.touch_last_active(ctx.user_id)

    # Build active-org context from JWT claims + a single org fetch (for name + policy state)
    active_org: MeOrgContextDTO | None = None
    if ctx.active_org_id is not None:
        org = await orgs.get(ctx.active_org_id)
        if org is not None and org.deleted_at is None:
            signed = (
                org.policy_signed_at is not None
                and org.policy_version == CURRENT_POLICY_VERSION
            )
            needs_resign = org.policy_signed_at is not None and not signed
            active_org = MeOrgContextDTO(
                id=org.id,
                name=org.name,
                slug=org.slug,
                role_slug=ctx.org_role or "member",
                permissions=sorted(ctx.permissions),
                policy_signed=signed,
                policy_version=org.policy_version,
                needs_resign=needs_resign,
            )

    # Available orgs — the user might belong to several
    available = [o.id for o, _ in await memberships.list_orgs_for_user(ctx.user_id)]

    await request.state.db.commit()
    return MeResponseDTO(
        user=UserSelfDTO.model_validate(user),
        is_platform_admin=ctx.is_platform_admin,
        active_organization=active_org,
        available_organization_ids=available,
    )


@router.patch(
    "/me",
    response_model=UserSelfDTO,
    summary="Update my own profile (whitelisted fields only — API3 BOPLA)",
)
async def update_me(
    payload: UserUpdateRequest,
    request: Request,
    ctx: AuthCtxDep,
    users: Annotated[UserRepository, Depends(get_users_repo)],
    audit: Annotated[AuditService, Depends(get_audit_service)],
) -> UserSelfDTO:
    user = await users.update_profile(
        ctx.user_id,
        full_name=payload.full_name,
        avatar_url=payload.avatar_url,
        phone=payload.phone,
        locale=payload.locale,
        timezone_name=payload.timezone,
    )
    if user is None:
        raise NotFoundError("user")
    await audit.record(
        action="user.profile_updated",
        organization_id=ctx.active_org_id,
        actor_user_id=ctx.user_id,
        target_type="user",
        target_id=str(ctx.user_id),
        metadata={"keys": [k for k, v in payload.model_dump(exclude_none=True).items()]},
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()
    return UserSelfDTO.model_validate(user)


@router.get(
    "/{user_id}",
    summary="Get another user's profile (org-scoped — BOPLA varies by caller)",
    description="""
Returns:
- `UserAdminDTO` if the caller is a platform admin.
- `UserSelfDTO` if the caller IS the requested user.
- `UserPublicDTO` if the caller is a member of the user's org.
- 404 otherwise (BOLA — API1).
    """,
)
async def get_user(
    user_id: UUID,
    ctx: AuthCtxDep,
    users: Annotated[UserRepository, Depends(get_users_repo)],
    memberships: Annotated[MembershipRepository, Depends(get_memberships_repo)],
) -> UserAdminDTO | UserSelfDTO | UserPublicDTO:
    user = await users.get(user_id)
    if user is None or user.status == "deleted":
        raise NotFoundError("user")

    if ctx.is_platform_admin:
        return UserAdminDTO.model_validate(user)
    if ctx.user_id == user_id:
        return UserSelfDTO.model_validate(user)

    # Must share an org
    if ctx.active_org_id is None:
        raise NotFoundError("user")
    membership = await memberships.get(ctx.active_org_id, user_id)
    if membership is None:
        raise NotFoundError("user")
    return UserPublicDTO.model_validate(user)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Request account deletion (RGPD Art. 17 / Code numérique Bénin Art. 391)",
    description="""
Soft-deletes the user (`status='deleted'`, `deleted_at=NOW`). A 30-day grace
period applies — until then, signing in restores the account. After that, all
personal data is purged from auth_db + iam_db; only audit log entries remain
(append-only, legitimate interest under RGPD Art. 6.1.f).

A `user.deletion_requested` outbox event triggers downstream cleanup
(invalidation of sessions in auth-service, removal from search indexes, etc.).

Re-auth + AAL2 enforced.
    """,
)
async def delete_me(
    request: Request,
    bg: BackgroundTasks,
    ctx: AuthCtxDep,
    settings: SettingsDep,
    users: Annotated[UserRepository, Depends(get_users_repo)],
    outbox: Annotated[OutboxRepository, Depends(get_outbox_repo)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
    audit: Annotated[AuditService, Depends(get_audit_service)],
) -> None:
    assert_aal_sufficient(ctx, AAL.AAL2)
    assert_recent_full_auth(ctx, max_age_hours=12)

    from datetime import datetime, timedelta, timezone

    user = await users.get(ctx.user_id)
    if user is None:
        raise NotFoundError("user")

    await users.soft_delete(ctx.user_id)

    grace_until = datetime.now(timezone.utc) + timedelta(days=settings.DELETION_GRACE_DAYS)

    await outbox.append(
        EventEnvelope(
            event_type=EventType.USER_DELETED,
            producer_service=settings.SERVICE_NAME,
            aggregate_type="user",
            aggregate_id=str(ctx.user_id),
            payload={
                "grace_until": grace_until.isoformat(),
                "via": "self_service",
                "ip": client_ip(request),
            },
        )
    )

    await audit.record(
        action="user.deletion_requested",
        organization_id=ctx.active_org_id,
        actor_user_id=ctx.user_id,
        target_type="user",
        target_id=str(ctx.user_id),
        metadata={
            "via": "self_service",
            "grace_days": settings.DELETION_GRACE_DAYS,
            "grace_until": grace_until.isoformat(),
            "legal_basis": [
                "GDPR Art. 17 (right to erasure)",
                "Benin Digital Code Art. 391+ (data subject rights)",
            ],
        },
        severity="critical",
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()

    bg.add_task(
        email_sender.send_deletion_requested,
        to=user.email,
        locale=user.locale or "fr",
        full_name=user.full_name,
        grace_until=grace_until.date().isoformat(),
    )
