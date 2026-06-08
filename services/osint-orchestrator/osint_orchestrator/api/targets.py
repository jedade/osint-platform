"""Target CRUD — tenant-scoped via `org_id` path segment."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from osint_common.authz import assert_org_member, assert_permission
from osint_common.errors import NotFoundError

from osint_orchestrator.deps import (
    AuthCtxDep,
    PolicyCompliantCtxDep,
    get_targets_repo,
)
from osint_orchestrator.dtos.targets import TargetCreateRequest, TargetDTO
from osint_orchestrator.repositories.targets import TargetRepository

router = APIRouter(prefix="/api/v1/orgs/{org_id}/targets", tags=["Targets"])


@router.get("", response_model=list[TargetDTO], summary="List org targets")
async def list_targets(
    org_id: UUID,
    ctx: AuthCtxDep,
    repo: Annotated[TargetRepository, Depends(get_targets_repo)],
) -> list[TargetDTO]:
    assert_org_member(ctx, org_id)
    rows = await repo.list_for_org(org_id)
    return [TargetDTO.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=TargetDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Create a target (domain / IP / email / org / person)",
)
async def create_target(
    org_id: UUID,
    payload: TargetCreateRequest,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    repo: Annotated[TargetRepository, Depends(get_targets_repo)],
) -> TargetDTO:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "scans:create")
    row = await repo.create(
        org_id=org_id,
        type=payload.type,
        value=payload.value,
        tags=payload.tags,
        created_by=ctx.user_id,
    )
    await request.state.db.commit()
    return TargetDTO.model_validate(row)


@router.get("/{target_id}", response_model=TargetDTO, summary="Get one target")
async def get_target(
    org_id: UUID,
    target_id: UUID,
    ctx: AuthCtxDep,
    repo: Annotated[TargetRepository, Depends(get_targets_repo)],
) -> TargetDTO:
    assert_org_member(ctx, org_id)
    row = await repo.get(target_id, org_id=org_id)
    if row is None:
        raise NotFoundError("target")
    return TargetDTO.model_validate(row)
