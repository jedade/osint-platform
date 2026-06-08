"""Audit log endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from osint_common.authz import assert_org_member, assert_permission
from osint_common.pagination import Page, PageParams

from iam_service.deps import AuthCtxDep, get_audit_repo
from iam_service.dtos.audit import AuditLogDTO
from iam_service.repositories.audit_logs import AuditLogRepository

router = APIRouter(prefix="/orgs/{org_id}/audit", tags=["Audit"])


@router.get(
    "",
    response_model=Page[AuditLogDTO],
    summary="List audit log entries for the organization",
)
async def list_audit(
    org_id: UUID,
    ctx: AuthCtxDep,
    pp: Annotated[PageParams, Depends(PageParams)],
    repo: Annotated[AuditLogRepository, Depends(get_audit_repo)],
) -> Page[AuditLogDTO]:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "audit:read")
    items, total = await repo.list_for_org(org_id, limit=pp.limit, offset=pp.offset)
    return Page[AuditLogDTO](
        items=[AuditLogDTO.model_validate(i) for i in items],
        total=total,
        limit=pp.limit,
        offset=pp.offset,
    )
