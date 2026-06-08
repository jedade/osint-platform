"""Score endpoints — per-scan score + per-target trend.

Reads only — score is computed deterministically at scan-completion time.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from osint_common.authz import assert_org_member
from osint_common.errors import NotFoundError

from osint_orchestrator.deps import (
    AuthCtxDep,
    get_scan_scores_repo,
    get_scans_repo,
    get_targets_repo,
)
from osint_orchestrator.dtos.scores import ScanScoreDTO, ScoreHistoryPointDTO
from osint_orchestrator.repositories.scan_scores import ScanScoreRepository
from osint_orchestrator.repositories.scans import ScanRepository
from osint_orchestrator.repositories.targets import TargetRepository

scan_router = APIRouter(prefix="/api/v1/orgs/{org_id}/scans/{scan_id}", tags=["Scores"])
target_router = APIRouter(prefix="/api/v1/orgs/{org_id}/targets/{target_id}", tags=["Scores"])
org_router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["Scores"])


@scan_router.get(
    "/score",
    response_model=ScanScoreDTO,
    summary="Security score for one scan (deterministic)",
)
async def get_scan_score(
    org_id: UUID,
    scan_id: UUID,
    ctx: AuthCtxDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    repo: Annotated[ScanScoreRepository, Depends(get_scan_scores_repo)],
) -> ScanScoreDTO:
    assert_org_member(ctx, org_id)
    scan = await scans_repo.get(scan_id, org_id=org_id)
    if scan is None:
        raise NotFoundError("scan")
    row = await repo.get_by_scan(scan_id)
    if row is None:
        raise NotFoundError("score")
    return ScanScoreDTO.model_validate(row)


@target_router.get(
    "/scores",
    response_model=list[ScoreHistoryPointDTO],
    summary="Score history for one target — most-recent first",
)
async def get_target_score_history(
    org_id: UUID,
    target_id: UUID,
    ctx: AuthCtxDep,
    targets_repo: Annotated[TargetRepository, Depends(get_targets_repo)],
    repo: Annotated[ScanScoreRepository, Depends(get_scan_scores_repo)],
) -> list[ScoreHistoryPointDTO]:
    assert_org_member(ctx, org_id)
    target = await targets_repo.get(target_id, org_id=org_id)
    if target is None:
        raise NotFoundError("target")
    rows = await repo.list_for_target(target_id, org_id=org_id)
    return [
        ScoreHistoryPointDTO(
            scan_id=r.scan_id,
            total=r.total,
            grade=r.grade,
            computed_at=r.computed_at,
        )
        for r in rows
    ]


@org_router.get(
    "/scores/latest",
    response_model=list[ScanScoreDTO],
    summary="Latest score per target in the org (Dashboard tile)",
)
async def get_latest_scores(
    org_id: UUID,
    ctx: AuthCtxDep,
    repo: Annotated[ScanScoreRepository, Depends(get_scan_scores_repo)],
) -> list[ScanScoreDTO]:
    assert_org_member(ctx, org_id)
    rows = await repo.latest_per_target(org_id)
    return [ScanScoreDTO.model_validate(r) for r in rows]
