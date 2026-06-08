"""Cross-cutting middleware.

- `RequestContextMiddleware` — assigns a request_id, opens a per-request DB
  session, exposes both via `request.state`.
- `SecurityHeadersMiddleware` — applies the canonical security header set.
- `BodySizeLimitMiddleware` — enforces a hard request-body cap (API4).
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp

from osint_common.security_headers import SECURITY_HEADERS

from auth_service.db.session import SessionFactory


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests with a Content-Length over `max_bytes` early (API4)."""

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
    """Attaches a request_id and a DB session to `request.state`.

    The session is created lazily inside endpoint handlers via the `get_session`
    dependency, but we also expose it on `request.state.db` so the auth
    endpoints can `await request.state.db.commit()` after orchestrating multi-
    repository operations.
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
