"""Onboarding state — the SPA stepper reads this to know where the user is.

`GET  /api/v1/orgs/{id}/onboarding`          — current state
`POST /api/v1/orgs/{id}/onboarding/complete-step` — mark `plan` or `tour` done

Policy signing has its own dedicated endpoints (api/policy.py) because it
involves an OTP + audit-critical state.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from osint_common.authz import assert_org_member
from osint_common.errors import NotFoundError

from iam_service.deps import (
    AuthCtxDep,
    client_ip,
    get_audit_service,
    get_orgs_repo,
    user_agent,
)
from iam_service.domain.audit_service import AuditService
from iam_service.dtos.policy import OnboardingCompleteStepRequest, OnboardingStateDTO
from iam_service.repositories.organizations import OrganizationRepository

router = APIRouter(prefix="/orgs/{org_id}/onboarding", tags=["Policy & onboarding"])


def _state_dto(org) -> OnboardingStateDTO:
    plan_chosen = org.plan_chosen_at is not None
    policy_signed = org.policy_signed_at is not None
    tour_completed = org.tour_completed_at is not None
    return OnboardingStateDTO(
        organization_id=org.id,
        account_created=True,
        plan_chosen=plan_chosen,
        plan_chosen_at=org.plan_chosen_at,
        policy_signed=policy_signed,
        policy_signed_at=org.policy_signed_at,
        tour_completed=tour_completed,
        tour_completed_at=org.tour_completed_at,
        completed=plan_chosen and policy_signed and tour_completed,
    )


@router.get(
    "",
    response_model=OnboardingStateDTO,
    summary="Get onboarding progress for the org",
)
async def get_state(
    org_id: UUID,
    ctx: AuthCtxDep,
    orgs: Annotated[OrganizationRepository, Depends(get_orgs_repo)],
) -> OnboardingStateDTO:
    assert_org_member(ctx, org_id)
    org = await orgs.get(org_id)
    if org is None or org.deleted_at is not None:
        raise NotFoundError("organization")
    return _state_dto(org)


@router.post(
    "/complete-step",
    response_model=OnboardingStateDTO,
    status_code=status.HTTP_200_OK,
    summary="Mark an onboarding step as done (plan or tour)",
)
async def complete_step(
    org_id: UUID,
    payload: OnboardingCompleteStepRequest,
    request: Request,
    ctx: AuthCtxDep,
    orgs: Annotated[OrganizationRepository, Depends(get_orgs_repo)],
    audit: Annotated[AuditService, Depends(get_audit_service)],
) -> OnboardingStateDTO:
    assert_org_member(ctx, org_id)
    org = await orgs.get(org_id)
    if org is None or org.deleted_at is not None:
        raise NotFoundError("organization")

    now = datetime.now(timezone.utc)
    if payload.step == "plan":
        if org.plan_chosen_at is None:
            org.plan_chosen_at = now
    elif payload.step == "tour":
        if org.tour_completed_at is None:
            org.tour_completed_at = now

    await audit.record(
        action=f"onboarding.{payload.step}_completed",
        organization_id=org.id,
        actor_user_id=ctx.user_id,
        target_type="organization",
        target_id=str(org.id),
        metadata={"step": payload.step},
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()
    return _state_dto(org)
