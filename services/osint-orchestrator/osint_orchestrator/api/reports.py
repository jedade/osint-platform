"""Report endpoints — fetch the AI narrative for a completed scan."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from osint_common.authz import assert_org_member, assert_permission
from osint_common.errors import NotFoundError
from osint_orchestrator.deps import (
    AuthCtxDep,
    LLMRouterDep,
    PolicyCompliantCtxDep,
    RedisDep,
    get_reports_repo,
    get_scan_runs_repo,
    get_scans_repo,
    get_targets_repo,
)
from osint_orchestrator.domain.report_service import ReportService
from osint_orchestrator.dtos.reports import ReportDTO, ReportStatusDTO
from osint_orchestrator.repositories.reports import ReportRepository
from osint_orchestrator.repositories.scan_runs import ScanRunRepository
from osint_orchestrator.repositories.scans import ScanRepository
from osint_orchestrator.repositories.targets import TargetRepository

router = APIRouter(prefix="/api/v1/orgs/{org_id}/scans/{scan_id}", tags=["Reports"])


@router.get(
    "/report",
    response_model=ReportDTO,
    summary="Get the AI narrative report for a scan",
)
async def get_report(
    org_id: UUID,
    scan_id: UUID,
    ctx: AuthCtxDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    repo: Annotated[ReportRepository, Depends(get_reports_repo)],
) -> ReportDTO:
    assert_org_member(ctx, org_id)
    scan = await scans_repo.get(scan_id, org_id=org_id)
    if scan is None:
        raise NotFoundError("scan")
    row = await repo.get_by_scan(scan_id)
    if row is None:
        raise NotFoundError("report")
    return ReportDTO.model_validate(row)


@router.get(
    "/report/status",
    response_model=ReportStatusDTO,
    summary="Lightweight poll: is the report ready?",
)
async def get_report_status(
    org_id: UUID,
    scan_id: UUID,
    ctx: AuthCtxDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    repo: Annotated[ReportRepository, Depends(get_reports_repo)],
) -> ReportStatusDTO:
    assert_org_member(ctx, org_id)
    scan = await scans_repo.get(scan_id, org_id=org_id)
    if scan is None:
        raise NotFoundError("scan")
    if scan.status not in ("completed", "aggregating"):
        return ReportStatusDTO(scan_id=scan_id, ready=False, reason="scan_not_complete")
    row = await repo.get_by_scan(scan_id)
    if row is None:
        return ReportStatusDTO(scan_id=scan_id, ready=False, reason="generating")
    return ReportStatusDTO(scan_id=scan_id, ready=True)


@router.post(
    "/report",
    response_model=ReportDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Generate the AI report (idempotent: returns existing one unless ?force=true)",
)
async def regenerate_report(
    org_id: UUID,
    scan_id: UUID,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    router_llm: LLMRouterDep,
    redis: RedisDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    runs_repo: Annotated[ScanRunRepository, Depends(get_scan_runs_repo)],
    targets_repo: Annotated[TargetRepository, Depends(get_targets_repo)],
    repo: Annotated[ReportRepository, Depends(get_reports_repo)],
    force: bool = Query(
        default=False,
        description=(
            "Set true to force a fresh LLM call even if a report already exists. "
            "Default false → returns the persisted report (no LLM call, no cost)."
        ),
    ),
) -> ReportDTO:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "scans:create")
    scan = await scans_repo.get(scan_id, org_id=org_id)
    if scan is None:
        raise NotFoundError("scan")
    if scan.status != "completed":
        raise HTTPException(status_code=409, detail="scan is not completed yet")

    # COST CONTROL: a scan produces one report. Once persisted, we don't
    # call the LLM again unless the user explicitly asks for force=true.
    # This is THE guard that prevents accidental re-billing from over-eager
    # frontend polling or background retries.
    existing = await repo.get_by_scan(scan_id)
    if existing is not None and not force:
        return ReportDTO.model_validate(existing)

    target = await targets_repo.get(scan.target_id, org_id=org_id)
    if target is None:
        raise NotFoundError("target")
    runs = await runs_repo.list_for_scan(scan_id)

    service = ReportService(router=router_llm, repo=repo)
    # Pass a fresh httpx client + redis so the report can pull live web refs.
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as http:
        await service.generate(
            target=target,
            scan=scan,
            runs=runs,
            org_id=str(org_id),
            http=http,
            redis=redis,
        )
    # service.generate() now always persists SOMETHING — either the LLM
    # response, the knowledge-based fallback, or the no-data stub. So we
    # never 502 from this route anymore; the user always gets a report.
    await request.state.db.commit()
    row = await repo.get_by_scan(scan_id)
    if row is None:
        # Truly unexpected: persistence didn't happen. Should never trip.
        raise HTTPException(status_code=500, detail="report persistence failed")
    return ReportDTO.model_validate(row)
