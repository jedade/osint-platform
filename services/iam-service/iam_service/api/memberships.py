"""Membership endpoints (per-org members list, role assignment, removal)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from osint_common.authz import assert_org_member, assert_permission

from iam_service.deps import (
    AuthCtxDep,
    PolicyCompliantCtxDep,
    client_ip,
    get_membership_service,
    get_memberships_repo,
    get_rbac_service,
    user_agent,
)
from iam_service.domain.membership_service import MembershipService
from iam_service.domain.rbac_service import RBACService
from iam_service.dtos.membership import MembershipDTO, RoleAssignRequest
from iam_service.repositories.memberships import MembershipRepository

router = APIRouter(prefix="/orgs/{org_id}/members", tags=["Memberships"])


@router.get(
    "",
    response_model=list[MembershipDTO],
    summary="List members of the organization",
)
async def list_members(
    org_id: UUID,
    ctx: AuthCtxDep,
    service: Annotated[MembershipService, Depends(get_membership_service)],
) -> list[MembershipDTO]:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "users:read")
    rows = await service.list_members(org_id)
    return [MembershipDTO.model_validate(r) for r in rows]


@router.put(
    "/{user_id}/role",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Assign a role to a member",
)
async def assign_role(
    org_id: UUID,
    user_id: UUID,
    payload: RoleAssignRequest,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    rbac: Annotated[RBACService, Depends(get_rbac_service)],
) -> None:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "roles:assign")
    await service.assign_role(
        organization_id=org_id,
        user_id=user_id,
        new_role_id=payload.role_id,
        actor_user_id=ctx.user_id,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await rbac.invalidate(user_id=user_id, organization_id=org_id)
    await request.state.db.commit()


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a member from the organization",
)
async def remove_member(
    org_id: UUID,
    user_id: UUID,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    rbac: Annotated[RBACService, Depends(get_rbac_service)],
) -> None:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "users:remove")
    await service.remove(
        organization_id=org_id,
        user_id=user_id,
        actor_user_id=ctx.user_id,
        ip=client_ip(request),
        user_agent=user_agent(request),
    )
    await rbac.invalidate(user_id=user_id, organization_id=org_id)
    await request.state.db.commit()
