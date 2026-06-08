"""Health + readiness + metrics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import text

from osint_common.telemetry import metrics_endpoint

from auth_service.deps import RedisDep, SessionDep

router = APIRouter(tags=["Health & Monitoring"])


@router.get("/health", summary="Liveness probe", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", summary="Readiness probe", include_in_schema=False)
async def ready(session: SessionDep, redis: RedisDep) -> dict[str, str]:
    await session.execute(text("SELECT 1"))
    await redis.ping()
    return {"status": "ready"}


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    body, content_type = metrics_endpoint()
    return Response(content=body, media_type=content_type)
