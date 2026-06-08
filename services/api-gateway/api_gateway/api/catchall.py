"""Catch-all proxy route.

Mounted LAST. Receives any request not handled by the explicit routes above
(health, docs, openapi.json) and runs it through `GatewayProxy.handle`.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

router = APIRouter()


# Match all paths under /api/v1/* — single catch-all per HTTP method.
@router.api_route(
    "/api/v1/{full_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
    include_in_schema=False,
)
async def proxy(request: Request, full_path: str) -> Response:
    return await request.app.state.proxy.handle(request)
