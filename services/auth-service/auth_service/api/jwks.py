"""Public JWKS endpoint (RFC 8615).

Exposes ALL currently-valid public keys (active + grace-period). Clients
(api-gateway, third parties integrating our JWTs) fetch this to validate
signatures. Cache it on the client side with `Cache-Control` respect.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from auth_service.deps import get_jwt_service
from auth_service.domain.jwt_service import JWTService, serialize_jwks

router = APIRouter(tags=["Authentication"])


@router.get(
    "/.well-known/jwks.json",
    summary="Public JWKS (JSON Web Key Set) for JWT validation",
    description="""
Returns all currently-valid RSA public keys. The active signing key + any
expiring-but-still-validating keys (rotation grace period).

Clients SHOULD cache this for up to 1 hour; the active key changes every 90
days but old keys remain valid for 30 days after rotation.
    """,
)
async def jwks(
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
) -> Response:
    document = await jwt_service.jwks()
    return Response(
        content=serialize_jwks(document),
        media_type="application/json",
        headers={"Cache-Control": "public, max-age=3600"},
    )
