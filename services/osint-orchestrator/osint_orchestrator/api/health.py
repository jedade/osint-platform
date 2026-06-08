"""Liveness / readiness / metrics endpoints.

The compose gateway hits /health every 10s.
Prometheus scrapes /metrics from `osint-orchestrator:8000/metrics` —
same port as the API so the metrics scraper doesn't need a sidecar.
"""

from __future__ import annotations

from fastapi import APIRouter, Response

from osint_common.telemetry import metrics_endpoint

router = APIRouter(tags=["Health"])


@router.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    body, content_type = metrics_endpoint()
    return Response(content=body, media_type=content_type)
