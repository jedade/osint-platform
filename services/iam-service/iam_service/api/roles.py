"""Roles + permissions listing (read-only at the API layer for Phase 3).

Phase 3 ships the catalogue + system roles only. Custom-role creation arrives
in Phase 4 when the api-gateway is wired and platform-admin endpoints land.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from osint_common.authz import assert_org_member, assert_permission

from iam_service.deps import (
    AuthCtxDep,
    get_perms_repo,
    get_roles_repo,
)
from iam_service.dtos.role import PermissionDTO, RoleDTO
from iam_service.repositories.permissions import PermissionRepository
from iam_service.repositories.roles import RoleRepository

router = APIRouter(prefix="/orgs/{org_id}/roles", tags=["Roles & Permissions"])


@router.get(
    "",
    response_model=list[RoleDTO],
    summary="List roles available in the organization (system + custom)",
)
async def list_roles(
    org_id: UUID,
    ctx: AuthCtxDep,
    roles: Annotated[RoleRepository, Depends(get_roles_repo)],
) -> list[RoleDTO]:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "roles:read")
    rows = await roles.list_for_org(org_id)
    out: list[RoleDTO] = []
    for r in rows:
        perms = await roles.list_permissions(r.id)
        out.append(
            RoleDTO(
                id=r.id,
                slug=r.slug,
                name=r.name,
                description=r.description,
                is_system=r.is_system,
                organization_id=r.organization_id,
                permissions=[p.slug for p in perms],
            )
        )
    return out


permissions_router = APIRouter(prefix="/permissions", tags=["Roles & Permissions"])


@permissions_router.get(
    "",
    response_model=list[PermissionDTO],
    summary="List all known permissions (read-only catalogue)",
)
async def list_permissions(
    ctx: AuthCtxDep,
    repo: Annotated[PermissionRepository, Depends(get_perms_repo)],
) -> list[PermissionDTO]:
    # Catalogue is public to any authenticated user — UI needs it to render role pickers.
    rows = await repo.list_all()
    return [PermissionDTO.model_validate(r) for r in rows]
