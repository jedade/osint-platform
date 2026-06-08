"""Invitation endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from pydantic import BaseModel, ConfigDict

from osint_common.authz import assert_org_member, assert_permission

from iam_service.deps import (
    AuthCtxDep,
    PolicyCompliantCtxDep,
    SettingsDep,
    client_ip,
    get_email_sender,
    get_invitation_service,
    get_invitations_repo,
    get_orgs_repo,
    get_users_repo,
    user_agent,
)
from iam_service.domain.invitation_service import InvitationService
from iam_service.dtos.invitation import (
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationDTO,
)
from iam_service.email.sender import EmailSender
from iam_service.repositories.invitations import InvitationRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.users import UserRepository

router = APIRouter(prefix="/orgs/{org_id}/invitations", tags=["Invitations"])


class _InvitationIssued(BaseModel):
    """Returned ONCE after creation — contains the raw token AND a ready-to-share
    accept URL. The SPA shows the URL as a fallback when the SMTP delivery
    fails silently (free dev tier / quota issues) so the inviter can copy it
    manually to the new member."""

    model_config = ConfigDict(extra="forbid")
    invitation_id: UUID
    token: str
    accept_url: str


@router.post(
    "",
    response_model=_InvitationIssued,
    status_code=status.HTTP_201_CREATED,
    summary="Send an invitation",
)
async def send_invitation(
    org_id: UUID,
    payload: InvitationCreateRequest,
    request: Request,
    bg: BackgroundTasks,
    ctx: PolicyCompliantCtxDep,
    settings: SettingsDep,
    service: Annotated[InvitationService, Depends(get_invitation_service)],
    orgs: Annotated[OrganizationRepository, Depends(get_orgs_repo)],
    users: Annotated[UserRepository, Depends(get_users_repo)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> _InvitationIssued:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "users:invite")
    issued = await service.invite(
        organization_id=org_id,
        email=payload.email,
        role_id=payload.role_id,
        actor_user_id=ctx.user_id,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()

    # Fetch org + inviter to build a rich email body; if either lookup fails
    # we still ship a usable email with the bare-minimum context.
    org = await orgs.get(org_id)
    inviter = await users.get(ctx.user_id)
    org_name = org.name if org else "OSINTIA"
    inviter_name = (inviter.full_name if inviter else None) or ctx.email
    accept_url = f"{settings.PUBLIC_API_URL}/accept-invitation?token={issued.token}"

    # Send out-of-band. The route still returns the raw token in the body so
    # admin UIs can show / copy / re-share it if the email was lost.
    bg.add_task(
        email_sender.send_invitation,
        to=payload.email,
        locale="fr",
        org_name=org_name,
        inviter_name=inviter_name,
        accept_url=accept_url,
    )

    return _InvitationIssued(
        invitation_id=issued.invitation_id,
        token=issued.token,
        accept_url=accept_url,
    )


@router.get(
    "",
    response_model=list[InvitationDTO],
    summary="List pending invitations",
)
async def list_invitations(
    org_id: UUID,
    ctx: AuthCtxDep,
    repo: Annotated[InvitationRepository, Depends(get_invitations_repo)],
) -> list[InvitationDTO]:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "users:invite")
    rows = await repo.list_for_org(org_id, status="pending")
    return [InvitationDTO.model_validate(r) for r in rows]


@router.delete(
    "/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke a pending invitation",
)
async def revoke_invitation(
    org_id: UUID,
    invitation_id: UUID,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    service: Annotated[InvitationService, Depends(get_invitation_service)],
) -> None:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "users:invite")
    await service.revoke(
        invitation_id=invitation_id,
        actor_user_id=ctx.user_id,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()


# ---------------------------------------------------------------------------
# Accept (no org_id — token is the authorization)
# ---------------------------------------------------------------------------
accept_router = APIRouter(prefix="/invitations", tags=["Invitations"])


@accept_router.post(
    "/accept",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Accept an invitation",
)
async def accept_invitation(
    payload: InvitationAcceptRequest,
    request: Request,
    ctx: AuthCtxDep,
    service: Annotated[InvitationService, Depends(get_invitation_service)],
) -> None:
    await service.accept(
        token=payload.token,
        accepting_user_id=ctx.user_id,
        accepting_user_email=ctx.email,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()
