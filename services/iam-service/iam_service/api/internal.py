"""Internal HMAC-protected endpoints, consumed by auth-service / api-gateway.

Endpoints:
- POST /internal/iam/resolve-context — given (user_id, optional org_id), returns
  the IAM context (active_org_id, role, permissions, is_platform_admin). This
  is what auth-service calls right after credentials check, to enrich the JWT
  claims it signs.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict

from iam_service.config import Settings
from iam_service.deps import (
    RedisDep,
    SettingsDep,
    get_memberships_repo,
    get_rbac_service,
    get_users_repo,
)
from iam_service.domain.rbac_service import RBACService
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.users import UserRepository
from osint_common.errors import AuthenticationError
from osint_common.hmac import HMACVerifier, InvalidHMACError

router = APIRouter(prefix="/internal", tags=["[internal]"], include_in_schema=False)


class _ResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    preferred_org_id: UUID | None = None


class _ResolvedOrg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    role_slug: str
    permissions: list[str]


class _ResolveResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    email: str
    full_name: str
    is_platform_admin: bool
    status: str
    active_org: _ResolvedOrg | None = None
    available_orgs: list[UUID] = []


class _RedisNonceStore:
    def __init__(self, redis) -> None:
        self._r = redis

    async def reserve(self, nonce: str, ttl_seconds: int) -> bool:
        key = f"hmac:nonce:{nonce}"
        return bool(await self._r.set(key, "1", ex=ttl_seconds, nx=True))


async def _verify_hmac(
    request: Request,
    settings: Settings,
    redis,
    *,
    service_name: str,
    timestamp: str,
    nonce: str,
    signature: str,
) -> None:
    body = await request.body()
    verifier = HMACVerifier(
        secret=settings.inter_service_secret_bytes,
        allowed_services=frozenset({"api-gateway", "auth-service"}),
        nonce_store=_RedisNonceStore(redis),
        timestamp_window_seconds=settings.INTER_SERVICE_TIMESTAMP_WINDOW_SECONDS,
        nonce_ttl_seconds=settings.INTER_SERVICE_NONCE_TTL_SECONDS,
    )
    try:
        await verifier.verify(
            method=request.method,
            path=request.url.path,
            body=body,
            service_name=service_name,
            timestamp=timestamp,
            nonce=nonce,
            signature=signature,
        )
    except InvalidHMACError as e:
        raise AuthenticationError("invalid inter-service signature") from e


@router.post(
    "/iam/resolve-context",
    response_model=_ResolveResponse,
)
async def resolve_context(
    payload: _ResolveRequest,
    request: Request,
    settings: SettingsDep,
    redis: RedisDep,
    users: Annotated[UserRepository, Depends(get_users_repo)],
    memberships: Annotated[MembershipRepository, Depends(get_memberships_repo)],
    rbac: Annotated[RBACService, Depends(get_rbac_service)],
    x_service_name: Annotated[str, Header(alias="X-Service-Name")],
    x_timestamp: Annotated[str, Header(alias="X-Timestamp")],
    x_nonce: Annotated[str, Header(alias="X-Nonce")],
    x_signature: Annotated[str, Header(alias="X-Signature")],
) -> _ResolveResponse:
    await _verify_hmac(
        request,
        settings,
        redis,
        service_name=x_service_name,
        timestamp=x_timestamp,
        nonce=x_nonce,
        signature=x_signature,
    )

    user = await users.get(payload.user_id)
    if user is None:
        raise AuthenticationError("user not found")

    orgs = await memberships.list_orgs_for_user(user.id)
    if not orgs:
        return _ResolveResponse(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_platform_admin=user.is_platform_admin,
            status=user.status,
        )

    # Pick the preferred org if the user is in it; otherwise the first.
    chosen = orgs[0]
    if payload.preferred_org_id is not None:
        for org, role in orgs:
            if org.id == payload.preferred_org_id:
                chosen = (org, role)
                break
    org, _role = chosen

    role_slug, perms = await rbac.get_permissions(user_id=user.id, organization_id=org.id)
    return _ResolveResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_platform_admin=user.is_platform_admin,
        status=user.status,
        active_org=_ResolvedOrg(
            organization_id=org.id,
            role_slug=role_slug or "member",
            permissions=perms,
        ),
        available_orgs=[o.id for o, _ in orgs],
    )
