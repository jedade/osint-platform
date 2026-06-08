"""Catalogue routes — families + engines (read-only, public to authed users)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from osint_orchestrator.deps import (
    AuthCtxDep,
    get_engines_repo,
    get_families_repo,
)
from osint_orchestrator.dtos.families import EngineDTO, FamilyDTO, ToolMetaDTO
from osint_orchestrator.repositories.engines import EngineRepository, FamilyRepository

router = APIRouter(prefix="/api/v1", tags=["Engines"])


@router.get("/families", response_model=list[FamilyDTO], summary="List enabled OSINT families")
async def list_families(
    _: AuthCtxDep,
    repo: Annotated[FamilyRepository, Depends(get_families_repo)],
) -> list[FamilyDTO]:
    rows = await repo.list_enabled()
    return [FamilyDTO.model_validate(r) for r in rows]


@router.get("/engines", response_model=list[EngineDTO], summary="List enabled engines")
async def list_engines(
    _: AuthCtxDep,
    repo: Annotated[EngineRepository, Depends(get_engines_repo)],
    family: Annotated[str | None, Query(max_length=32)] = None,
) -> list[EngineDTO]:
    rows = await repo.list_enabled(family=family)
    return [_engine_to_dto(r) for r in rows]


def _engine_to_dto(row) -> EngineDTO:
    tools_raw = row.tools_json or []
    tools = [ToolMetaDTO.model_validate(t) for t in tools_raw]
    return EngineDTO(
        slug=row.slug,
        family_slug=row.family_slug,
        name=row.name,
        description=row.description,
        version=row.version,
        status=row.status,
        passive_only=row.passive_only,
        target_types=list(row.target_types or []),
        tools=tools,
        output_schema=row.output_schema_json or {},
        created_at=row.created_at,
    )
