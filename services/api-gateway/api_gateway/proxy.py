"""Reverse-proxy core.

Flow per request:
1. Match path against the routing table; 404 if no match.
2. Drop any client-supplied `X-*` and `Authorization` headers from the outbound
   set (we'll re-inject the trusted ones we built ourselves).
3. If the route requires auth:
   a. Extract the bearer token.
   b. Validate it against the local JWKS cache.
   c. Check JTI blacklist in Redis.
   d. Apply per-user rate limit.
   e. Build trust headers from claims; inject them.
4. Forward request to the backend, stream response back to the client.

Pass-through hop-by-hop headers are filtered (RFC 7230 §6.1).
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx
import structlog
from fastapi import Request, Response
from starlette.responses import StreamingResponse

from osint_common.errors import AuthenticationError

from api_gateway.auth_context import headers_from_claims
from api_gateway.config import Settings
from api_gateway.jti_blacklist import JTIBlacklist
from api_gateway.jwks import JWKSValidator
from api_gateway.rate_limiter import RateLimiter
from api_gateway.routing import RouteRule, match

logger = structlog.get_logger(__name__)

# Hop-by-hop headers per RFC 7230 §6.1 — never forwarded.
_HOP_HEADERS = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        # Plus a few app-specific ones we don't want clients to send through
        "host",
    }
)

# Client-supplied headers we MUST NOT forward.
# All X-* trust headers + Authorization (gateway re-injects only what it built).
def _is_forbidden_inbound(name: str) -> bool:
    lower = name.lower()
    if lower in _HOP_HEADERS:
        return True
    if lower == "authorization":
        return True
    if lower.startswith("x-"):
        return True  # nuke everything; we inject our own X-* set explicitly
    return False


def _is_forbidden_outbound(name: str) -> bool:
    return name.lower() in _HOP_HEADERS


@dataclass(slots=True)
class GatewayProxy:
    settings: Settings
    jwks: JWKSValidator
    blacklist: JTIBlacklist
    rate_limiter: RateLimiter
    client: httpx.AsyncClient

    async def handle(self, request: Request) -> Response:
        # 1. Routing
        route = match(request.url.path)
        if route is None:
            return _error(404, "NOT_FOUND", "No route matches this path")

        # 2. Body (read once)
        body = await request.body()
        if len(body) > self.settings.MAX_BODY_BYTES:
            return _error(413, "PAYLOAD_TOO_LARGE", "Request body too large")

        # 3. Build sanitized inbound header set
        out_headers: dict[str, str] = {}
        for k, v in request.headers.items():
            if not _is_forbidden_inbound(k):
                out_headers[k] = v

        # 4. Auth
        if route.requires_auth:
            try:
                claims = await self._authenticate(request)
            except AuthenticationError as e:
                return _error(401, "INVALID_TOKEN", str(e))

            # Per-user rate limit
            sub = str(claims.get("sub"))
            is_admin = bool(claims.get("is_platform_admin"))
            limit = (
                self.settings.RATE_LIMIT_ADMIN_PER_USER_PER_HOUR
                if is_admin
                else self.settings.RATE_LIMIT_AUTH_PER_USER_PER_HOUR
            )
            try:
                await self.rate_limiter.check_and_increment(
                    key=f"user:{sub}", limit=limit, window_seconds=3600,
                )
            except Exception as e:  # noqa: BLE001 — surfacing rate limit
                from osint_common.errors import RateLimitError
                if isinstance(e, RateLimitError):
                    headers = {}
                    if e.retry_after_seconds:
                        headers["Retry-After"] = str(e.retry_after_seconds)
                    return _error(429, "RATE_LIMITED", "Too many requests", headers=headers)
                raise

            # Inject trust headers (overrides anything that may have leaked through)
            out_headers.update(headers_from_claims(claims))
        else:
            # Per-IP rate limit for public endpoints
            ip = _client_ip(request)
            try:
                await self.rate_limiter.check_and_increment(
                    key=f"ip:{ip}",
                    limit=self.settings.RATE_LIMIT_UNAUTH_PER_IP_PER_MIN,
                    window_seconds=60,
                )
            except Exception as e:  # noqa: BLE001
                from osint_common.errors import RateLimitError
                if isinstance(e, RateLimitError):
                    headers = {}
                    if e.retry_after_seconds:
                        headers["Retry-After"] = str(e.retry_after_seconds)
                    return _error(429, "RATE_LIMITED", "Too many requests", headers=headers)
                raise

        # Always propagate request id and original IP
        forwarded_for = request.headers.get("x-forwarded-for") or _client_ip(request)
        out_headers["X-Forwarded-For"] = forwarded_for
        if "x-request-id" not in {k.lower() for k in out_headers}:
            import uuid
            out_headers["X-Request-ID"] = str(uuid.uuid4())

        # 5. Forward
        upstream_url = route.backend_url.rstrip("/") + request.url.path
        if request.url.query:
            upstream_url += f"?{request.url.query}"

        try:
            upstream_response = await self.client.request(
                method=request.method,
                url=upstream_url,
                content=body if body else None,
                headers=out_headers,
                timeout=httpx.Timeout(
                    self.settings.UPSTREAM_TIMEOUT_SECONDS,
                    connect=self.settings.UPSTREAM_CONNECT_TIMEOUT_SECONDS,
                ),
            )
        except httpx.TimeoutException:
            return _error(504, "UPSTREAM_TIMEOUT", "Upstream service timed out")
        except httpx.HTTPError as e:
            logger.error("upstream_error", url=upstream_url, error=str(e))
            return _error(502, "BAD_GATEWAY", "Upstream service error")

        # 6. Filter response headers, return
        response_headers = {
            k: v for k, v in upstream_response.headers.items()
            if not _is_forbidden_outbound(k)
        }
        return Response(
            content=upstream_response.content,
            status_code=upstream_response.status_code,
            headers=response_headers,
            media_type=upstream_response.headers.get("content-type"),
        )

    async def _authenticate(self, request: Request) -> dict:
        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            raise AuthenticationError("missing bearer token")
        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            raise AuthenticationError("empty token")

        claims = await self.jwks.validate(token)

        jti = claims.get("jti")
        if jti and await self.blacklist.is_revoked(jti):
            raise AuthenticationError("token revoked")
        return claims


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "0.0.0.0"


def _error(status: int, code: str, message: str, *, headers: dict[str, str] | None = None) -> Response:
    import json
    import uuid
    from datetime import datetime, timezone
    body = json.dumps(
        {
            "error": {
                "code": code,
                "message": message,
                "details": {},
                "request_id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "docs_url": f"https://docs.osint-platform.com/errors/{code}",
            }
        },
        separators=(",", ":"),
    ).encode("utf-8")
    return Response(
        content=body,
        status_code=status,
        headers=headers or {},
        media_type="application/json",
    )
