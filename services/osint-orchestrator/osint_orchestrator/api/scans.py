"""Scan orchestration endpoints.

POST /scans launches a scan: creates the `scans` row + N `scan_runs` rows
(one per requested engine), then schedules execution via FastAPI's
BackgroundTasks. The HTTP response returns immediately with the scan_id; the
caller polls `GET /scans/{id}` (Sprint 2: SSE `/stream`).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status

from osint_common.authz import assert_org_member, assert_permission
from osint_common.errors import BusinessRuleError, NotFoundError
from osint_orchestrator.db.session import SessionFactory
from osint_orchestrator.deps import (
    AuthCtxDep,
    LLMRouterDep,
    PolicyCompliantCtxDep,
    get_engines_repo,
    get_scan_runs_repo,
    get_scans_repo,
    get_targets_repo,
)
from osint_orchestrator.domain.scan_executor import execute_scan
from osint_orchestrator.dtos.scans import (
    ScanCreatedDTO,
    ScanCreateRequest,
    ScanDetailDTO,
    ScanDTO,
    ScanRunDTO,
)
from osint_orchestrator.repositories.engines import EngineRepository
from osint_orchestrator.repositories.scan_runs import ScanRunRepository
from osint_orchestrator.repositories.scans import ScanRepository
from osint_orchestrator.repositories.targets import TargetRepository

router = APIRouter(prefix="/api/v1/orgs/{org_id}/scans", tags=["Scans"])


@router.get("", response_model=list[ScanDTO], summary="List recent scans")
async def list_scans(
    org_id: UUID,
    ctx: AuthCtxDep,
    repo: Annotated[ScanRepository, Depends(get_scans_repo)],
) -> list[ScanDTO]:
    assert_org_member(ctx, org_id)
    rows = await repo.list_for_org(org_id)
    return [ScanDTO.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=ScanCreatedDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Launch a scan (async; poll /scans/{id} for progress)",
)
async def create_scan(
    org_id: UUID,
    payload: ScanCreateRequest,
    request: Request,
    bg: BackgroundTasks,
    ctx: PolicyCompliantCtxDep,
    llm_router: LLMRouterDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    runs_repo: Annotated[ScanRunRepository, Depends(get_scan_runs_repo)],
    targets_repo: Annotated[TargetRepository, Depends(get_targets_repo)],
    engines_repo: Annotated[EngineRepository, Depends(get_engines_repo)],
) -> ScanCreatedDTO:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "scans:create")

    target = await targets_repo.get(payload.target_id, org_id=org_id)
    if target is None:
        raise NotFoundError("target")

    # Validate every requested engine is enabled + supports this target type.
    available = await engines_repo.list_enabled()
    available_by_slug = {e.slug: e for e in available}
    unknown = [s for s in payload.engine_slugs if s not in available_by_slug]
    if unknown:
        raise BusinessRuleError(
            "unknown or disabled engine(s)",
            details={"engines": unknown},
        )
    incompatible = [
        s
        for s in payload.engine_slugs
        if target.type not in (available_by_slug[s].target_types or [])
    ]
    if incompatible:
        raise BusinessRuleError(
            "engine(s) don't support this target type",
            details={"engines": incompatible, "target_type": target.type},
        )

    scan = await scans_repo.create(
        org_id=org_id,
        target_id=payload.target_id,
        profile=payload.profile,
        engine_slugs=list(payload.engine_slugs),
        requested_by=ctx.user_id,
    )
    await runs_repo.create_batch(scan_id=scan.id, engine_slugs=list(payload.engine_slugs))
    await request.state.db.commit()

    # Kick off execution AFTER the response is flushed. The BG task uses its
    # own session via SessionFactory — `request.state.db` is gone by then.
    # llm_router is captured by reference (singleton on app.state).
    bg.add_task(
        execute_scan,
        scan_id=scan.id,
        session_factory=SessionFactory,
        llm_router=llm_router,
    )

    return ScanCreatedDTO(
        scan_id=scan.id,
        status=scan.status,
        engine_count=len(payload.engine_slugs),
    )


@router.get(
    "/{scan_id}",
    response_model=ScanDetailDTO,
    summary="Scan + per-engine run details",
)
async def get_scan(
    org_id: UUID,
    scan_id: UUID,
    ctx: AuthCtxDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    runs_repo: Annotated[ScanRunRepository, Depends(get_scan_runs_repo)],
) -> ScanDetailDTO:
    assert_org_member(ctx, org_id)
    scan = await scans_repo.get(scan_id, org_id=org_id)
    if scan is None:
        raise NotFoundError("scan")
    runs = await runs_repo.list_for_scan(scan_id)
    return ScanDetailDTO(
        scan=ScanDTO.model_validate(scan),
        runs=[ScanRunDTO.model_validate(r) for r in runs],
    )
