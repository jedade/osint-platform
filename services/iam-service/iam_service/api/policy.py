"""Policy signing endpoints (RGPD + Bénin Code du numérique Art. 269+).

Three endpoints:
- GET    /api/v1/orgs/{id}/policy/status        — current signing state
- POST   /api/v1/orgs/{id}/policy/sign/request  — issue OTP by email
- POST   /api/v1/orgs/{id}/policy/sign/confirm  — verify OTP, record signature
- POST   /api/v1/orgs/{id}/policy/sign/inline   — alternative: type the org name
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status

from iam_service.deps import (
    AuthCtxDep,
    client_ip,
    get_email_sender,
    get_policy_signing_service,
    user_agent,
)
from iam_service.domain.policy_signing_service import PolicySigningService
from iam_service.domain.policy_versions import CURRENT_POLICY_VERSION
from iam_service.dtos.policy import (
    PolicySignConfirmRequest,
    PolicySignInlineRequest,
    PolicySignRequestRequest,
    PolicySignRequestResponse,
    PolicyStatusDTO,
)
from iam_service.email.sender import EmailSender
from osint_common.auth.context import AAL
from osint_common.authz import (
    assert_aal_sufficient,
    assert_org_member,
    assert_recent_full_auth,
)

router = APIRouter(prefix="/orgs/{org_id}/policy", tags=["Policy & onboarding"])


@router.get(
    "/status",
    response_model=PolicyStatusDTO,
    summary="Where the org stands regarding the current security charter",
)
async def policy_status(
    org_id: UUID,
    ctx: AuthCtxDep,
    request: Request,
) -> PolicyStatusDTO:
    assert_org_member(ctx, org_id)
    from iam_service.repositories.organizations import OrganizationRepository
    from osint_common.errors import NotFoundError

    org = await OrganizationRepository(request.state.db).get(org_id)
    if org is None or org.deleted_at is not None:
        raise NotFoundError("organization")
    signed = org.policy_signed_at is not None
    needs_resign = signed and org.policy_version != CURRENT_POLICY_VERSION
    return PolicyStatusDTO(
        organization_id=org.id,
        current_policy_version=CURRENT_POLICY_VERSION,
        signed=signed and not needs_resign,
        signed_at=org.policy_signed_at,
        signed_version=org.policy_version,
        signed_locale=org.policy_locale,
        signed_via=org.policy_signed_via,  # type: ignore[arg-type]
        signed_by_user_id=org.policy_signed_by_user_id,
        needs_resign=needs_resign,
    )


@router.post(
    "/sign/request",
    response_model=PolicySignRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Issue an OTP by email to bind the organization to the security charter",
    description="""
The caller MUST be an OWNER of the org and have signed in within the last 12h
(NIST §7.2). A 6-digit code is emailed; confirm with `/policy/sign/confirm`.

Legal basis:
- GDPR Art. 7 — informed and unambiguous consent.
- eIDAS 910/2014 — simple electronic signature (control of email account).
- Bénin Loi 2017-20 (Code du numérique) Art. 269+ — signature électronique simple.
    """,
)
async def request_policy_otp(
    org_id: UUID,
    payload: PolicySignRequestRequest,
    request: Request,
    bg: BackgroundTasks,
    ctx: AuthCtxDep,
    service: Annotated[PolicySigningService, Depends(get_policy_signing_service)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> PolicySignRequestResponse:
    assert_org_member(ctx, org_id)
    assert_aal_sufficient(ctx, AAL.AAL2)
    assert_recent_full_auth(ctx, max_age_hours=12)

    issued, user_email, org = await service.request_otp(
        organization_id=org_id,
        user_id=ctx.user_id,
        locale=payload.locale,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()

    bg.add_task(
        email_sender.send_policy_otp,
        to=user_email,
        locale=payload.locale,
        code=issued.code,
        org_name=org.name,
        ip=client_ip(request),
    )
    return PolicySignRequestResponse(
        challenge_id=issued.challenge_id,
        expires_in=int(
            (issued.expires_at - issued.expires_at.replace(microsecond=0)).total_seconds()
        )
        or 600,
    )


@router.post(
    "/sign/confirm",
    response_model=PolicyStatusDTO,
    summary="Confirm the OTP and record the organization's signature",
)
async def confirm_policy_otp(
    org_id: UUID,
    payload: PolicySignConfirmRequest,
    request: Request,
    bg: BackgroundTasks,
    ctx: AuthCtxDep,
    service: Annotated[PolicySigningService, Depends(get_policy_signing_service)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> PolicyStatusDTO:
    assert_org_member(ctx, org_id)
    assert_aal_sufficient(ctx, AAL.AAL2)
    assert_recent_full_auth(ctx, max_age_hours=12)

    org = await service.confirm_otp(
        organization_id=org_id,
        user_id=ctx.user_id,
        code=payload.code,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()

    bg.add_task(
        email_sender.send_policy_signed,
        to=ctx.email,
        locale=org.policy_locale or "fr",
        org_name=org.name,
        policy_version=CURRENT_POLICY_VERSION,
        signed_at=org.policy_signed_at.isoformat() if org.policy_signed_at else "",
    )
    return PolicyStatusDTO(
        organization_id=org.id,
        current_policy_version=CURRENT_POLICY_VERSION,
        signed=True,
        signed_at=org.policy_signed_at,
        signed_version=org.policy_version,
        signed_locale=org.policy_locale,
        signed_via="code",
        signed_by_user_id=org.policy_signed_by_user_id,
        needs_resign=False,
    )


@router.post(
    "/sign/inline",
    response_model=PolicyStatusDTO,
    summary="Inline signature: user types the org name verbatim",
    description=(
        "Alternative to OTP. Same legal weight as long as the user is AAL2 "
        "with recent full-auth. The typed string must match the org's display "
        "name (case-insensitive, trimmed)."
    ),
)
async def sign_policy_inline(
    org_id: UUID,
    payload: PolicySignInlineRequest,
    request: Request,
    bg: BackgroundTasks,
    ctx: AuthCtxDep,
    service: Annotated[PolicySigningService, Depends(get_policy_signing_service)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> PolicyStatusDTO:
    assert_org_member(ctx, org_id)
    assert_aal_sufficient(ctx, AAL.AAL2)
    assert_recent_full_auth(ctx, max_age_hours=12)

    org = await service.sign_inline(
        organization_id=org_id,
        user_id=ctx.user_id,
        typed_org_name=payload.typed_organization_name,
        locale=payload.locale,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()

    bg.add_task(
        email_sender.send_policy_signed,
        to=ctx.email,
        locale=payload.locale,
        org_name=org.name,
        policy_version=CURRENT_POLICY_VERSION,
        signed_at=org.policy_signed_at.isoformat() if org.policy_signed_at else "",
    )
    return PolicyStatusDTO(
        organization_id=org.id,
        current_policy_version=CURRENT_POLICY_VERSION,
        signed=True,
        signed_at=org.policy_signed_at,
        signed_version=org.policy_version,
        signed_locale=org.policy_locale,
        signed_via="signature",
        signed_by_user_id=org.policy_signed_by_user_id,
        needs_resign=False,
    )
