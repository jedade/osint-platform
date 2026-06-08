"""FastAPI exception handlers — uniform error envelope (docs/API.md)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from osint_common.errors import DomainError, ErrorCode, RateLimitError

logger = structlog.get_logger(__name__)


def _envelope(
    *,
    code: str,
    message: str,
    request_id: uuid.UUID,
    details: dict | None = None,
) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": str(request_id),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "docs_url": f"https://docs.osint-platform.com/errors/{code}",
        }
    }


def register(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
        headers = {}
        if isinstance(exc, RateLimitError) and exc.retry_after_seconds is not None:
            headers["Retry-After"] = str(exc.retry_after_seconds)
        logger.warning(
            "domain_error",
            code=exc.code.value,
            status=exc.http_status,
            request_id=request_id,
            path=request.url.path,
        )
        return JSONResponse(
            status_code=exc.http_status,
            content=_envelope(
                code=exc.code.value,
                message=exc.message,
                request_id=uuid.UUID(request_id) if isinstance(request_id, str) else request_id,
                details=exc.details,
            ),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
        # SECURITY: don't leak internal field paths in production
        details = {"errors": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()[:5]]}
        return JSONResponse(
            status_code=400,
            content=_envelope(
                code=ErrorCode.VALIDATION_ERROR.value,
                message="Request validation failed",
                request_id=uuid.UUID(request_id) if isinstance(request_id, str) else request_id,
                details=details,
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
        logger.error(
            "unhandled_exception",
            error_type=type(exc).__name__,
            request_id=request_id,
            path=request.url.path,
            exc_info=exc,
        )
        # NEVER leak stack trace / internal message in production
        return JSONResponse(
            status_code=500,
            content=_envelope(
                code=ErrorCode.INTERNAL_ERROR.value,
                message="Internal error",
                request_id=uuid.UUID(request_id) if isinstance(request_id, str) else request_id,
            ),
        )
