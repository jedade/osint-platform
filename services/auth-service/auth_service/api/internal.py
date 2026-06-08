"""Internal endpoints — HMAC-protected, called by api-gateway and iam-service.

These are NOT documented publicly (Swagger marks them x-internal).

Endpoints:
- POST /internal/auth/validate-token — fast JWT validity check + revocation lookup.
"""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict

from auth_service.config import Settings
from auth_service.deps import RedisDep, SettingsDep, get_jti_blacklist, get_jwt_service
from auth_service.domain.jti_blacklist import JTIBlacklist
from auth_service.domain.jwt_service import JWTService
from osint_common.errors import AuthenticationError
from osint_common.hmac import HMACVerifier, InvalidHMACError

router = APIRouter(prefix="/internal", tags=["[internal]"], include_in_schema=False)


class _ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str


class _ValidateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    valid: bool
    user_id: str | None = None
    email: str | None = None
    aal: str | None = None
    permissions: list[str] = []
    is_platform_admin: bool = False
    active_org_id: str | None = None
    org_role: str | None = None
    session_id: str | None = None
    jti: str | None = None
    error: str | None = None


class _RedisNonceStore:
    """Adapter so HMACVerifier can use our Redis client."""

    def __init__(self, redis) -> None:
        self._redis = redis

    async def reserve(self, nonce: str, ttl_seconds: int) -> bool:
        # SET NX = only if missing; equivalent to "reserve" semantics
        key = f"hmac:nonce:{nonce}"
        result = await self._redis.set(key, "1", ex=ttl_seconds, nx=True)
        return bool(result)


async def _verify_hmac(
    request: Request,
    settings: Settings,
    redis,
    *,
    x_service_name: str,
    x_request_id: str,
    x_timestamp: str,
    x_nonce: str,
    x_signature: str,
) -> None:
    body = await request.body()
    verifier = HMACVerifier(
        secret=settings.inter_service_secret_bytes,
        allowed_services=frozenset({"api-gateway", "iam-service"}),
        nonce_store=_RedisNonceStore(redis),
        timestamp_window_seconds=settings.INTER_SERVICE_TIMESTAMP_WINDOW_SECONDS,
        nonce_ttl_seconds=settings.INTER_SERVICE_NONCE_TTL_SECONDS,
    )
    try:
        await verifier.verify(
            method=request.method,
            path=request.url.path,
            body=body,
            service_name=x_service_name,
            timestamp=x_timestamp,
            nonce=x_nonce,
            signature=x_signature,
        )
    except InvalidHMACError as e:
        # NEVER expose the reason
        raise AuthenticationError("invalid inter-service signature") from e


@router.post(
    "/auth/validate-token",
    response_model=_ValidateResponse,
)
async def validate_token(
    payload: _ValidateRequest,
    request: Request,
    settings: SettingsDep,
    redis: RedisDep,
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
    jti_blacklist: Annotated[JTIBlacklist, Depends(get_jti_blacklist)],
    x_service_name: Annotated[str, Header(alias="X-Service-Name")],
    x_request_id: Annotated[str, Header(alias="X-Request-ID")],
    x_timestamp: Annotated[str, Header(alias="X-Timestamp")],
    x_nonce: Annotated[str, Header(alias="X-Nonce")],
    x_signature: Annotated[str, Header(alias="X-Signature")],
) -> _ValidateResponse:
    await _verify_hmac(
        request,
        settings,
        redis,
        x_service_name=x_service_name,
        x_request_id=x_request_id,
        x_timestamp=x_timestamp,
        x_nonce=x_nonce,
        x_signature=x_signature,
    )

    try:
        claims = await jwt_service.validate(payload.token)
    except AuthenticationError as e:
        return _ValidateResponse(valid=False, error=str(e))
    except jwt.PyJWTError as e:
        return _ValidateResponse(valid=False, error=str(e))

    jti = claims.get("jti")
    if jti and await jti_blacklist.is_revoked(jti):
        return _ValidateResponse(valid=False, error="token revoked")

    return _ValidateResponse(
        valid=True,
        user_id=claims.get("sub"),
        email=claims.get("email"),
        aal=claims.get("aal"),
        permissions=claims.get("permissions", []),
        is_platform_admin=claims.get("is_platform_admin", False),
        active_org_id=claims.get("active_org_id"),
        org_role=claims.get("org_role"),
        session_id=claims.get("session_id"),
        jti=jti,
    )
