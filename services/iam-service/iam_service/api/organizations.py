"""Organization endpoints with BOLA prevention (assert_org_member returns 404)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from osint_common.authz import (
    assert_org_member,
    assert_permission,
    assert_recent_full_auth,
)

from iam_service.deps import (
    AuthCtxDep,
    PolicyCompliantCtxDep,
    client_ip,
    get_organization_service,
    user_agent,
)
from iam_service.domain.organization_service import OrganizationService
from iam_service.dtos.organization import (
    OrganizationCreateRequest,
    OrganizationDTO,
    OrganizationUpdateRequest,
)

router = APIRouter(prefix="/orgs", tags=["Organizations"])


@router.post(
    "",
    response_model=OrganizationDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new organization (rich profile)",
)
async def create_org(
    payload: OrganizationCreateRequest,
    request: Request,
    ctx: AuthCtxDep,
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> OrganizationDTO:
    org = await service.create(
        name=payload.name,
        org_type=payload.type,
        actor_user_id=ctx.user_id,
        ip=client_ip(request),
        user_agent=user_agent(request),
        legal_name=payload.legal_name,
        industry=payload.industry,
        size=payload.size,
        country=payload.country,
        website=payload.website,
        description=payload.description,
    )
    await request.state.db.commit()
    return OrganizationDTO.model_validate(org)


@router.get(
    "/{org_id}",
    response_model=OrganizationDTO,
    summary="Get an organization (BOLA-safe)",
)
async def get_org(
    org_id: UUID,
    ctx: AuthCtxDep,
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> OrganizationDTO:
    assert_org_member(ctx, org_id)
    org = await service.get(org_id)
    return OrganizationDTO.model_validate(org)


@router.patch(
    "/{org_id}",
    response_model=OrganizationDTO,
    summary="Update the organization profile",
)
async def update_org(
    org_id: UUID,
    payload: OrganizationUpdateRequest,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> OrganizationDTO:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "org:update")
    org = await service.update(
        org_id=org_id,
        patch=payload.model_dump(exclude_none=True),
        actor_user_id=ctx.user_id,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()
    return OrganizationDTO.model_validate(org)


@router.delete(
    "/{org_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete the organization (re-auth required — NIST §7.2)",
)
async def delete_org(
    org_id: UUID,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> None:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "org:delete")
    assert_recent_full_auth(ctx, max_age_hours=12)
    await service.delete(
        org_id=org_id,
        actor_user_id=ctx.user_id,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await request.state.db.commit()
