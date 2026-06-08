"""Cross-cutting middleware (same shape as auth/iam)."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp

from osint_common.security_headers import SECURITY_HEADERS

from osint_orchestrator.db.session import SessionFactory


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, *, max_bytes: int = 1_048_576) -> None:
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        cl = request.headers.get("content-length")
        if cl:
            try:
                if int(cl) > self.max_bytes:
                    return JSONResponse(
                        {
                            "error": {
                                "code": "PAYLOAD_TOO_LARGE",
                                "message": "Request body too large",
                                "details": {"max_bytes": self.max_bytes},
                                "request_id": str(uuid.uuid4()),
                            }
                        },
                        status_code=413,
                    )
            except ValueError:
                pass
        return await call_next(request)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches request_id + a DB session on `request.state`. See auth-service
    middleware for the full rationale (single session → matching commit point).
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        async with SessionFactory() as session:
            request.state.db = session
            try:
                response = await call_next(request)
                response.headers["X-Request-ID"] = request.state.request_id
                return response
            except Exception:
                await session.rollback()
                raise
