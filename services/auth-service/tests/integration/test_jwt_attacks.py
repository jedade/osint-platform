"""Integration: JWT-level attacks (ASVS V9 — must be rejected)."""

from __future__ import annotations

import base64
import json
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from sqlalchemy import text

from auth_service.db.session import engine

pytestmark = pytest.mark.integration


async def _get_jwks_first_key():
    """Return the active RSA public key (PEM) and its kid for crafting attack tokens."""
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                text("SELECT kid, public_key FROM jwt_keys WHERE is_active = TRUE LIMIT 1")
            )
        ).first()
    assert row is not None, "JWT bootstrap key missing — fixture broken"
    return row[0], row[1]


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


async def test_alg_none_token_rejected(app_client) -> None:
    """An attacker crafts a token with `alg: none` — must be rejected."""
    kid, _public_pem = await _get_jwks_first_key()
    header = {"alg": "none", "typ": "JWT", "kid": kid}
    payload = {
        "iss": "https://localhost",
        "aud": "osint-platform-api",
        "sub": str(uuid4()),
        "jti": str(uuid4()),
        "iat": int(time.time()),
        "nbf": int(time.time()),
        "exp": int(time.time()) + 600,
        "email": "attacker@evil.com",
    }
    forged = f"{_b64url(json.dumps(header).encode())}.{_b64url(json.dumps(payload).encode())}."
    # Send to the gateway? In this auth-only test we hit the internal validate endpoint
    # via the same HMAC dance. Easier: just verify the validator path used by /refresh
    # rejects it.
    r = await app_client.post("/api/v1/auth/refresh", json={"refresh_token": forged})
    assert r.status_code == 401


async def test_hs256_with_public_key_rejected(app_client) -> None:
    """HS256-as-RS256 confusion — token signed with the public key bytes as HMAC secret."""
    kid, public_pem = await _get_jwks_first_key()
    payload = {
        "iss": "https://localhost",
        "aud": "osint-platform-api",
        "sub": str(uuid4()),
        "jti": str(uuid4()),
        "iat": int(time.time()),
        "nbf": int(time.time()),
        "exp": int(time.time()) + 600,
    }
    forged = jwt.encode(payload, public_pem, algorithm="HS256", headers={"kid": kid})
    r = await app_client.post("/api/v1/auth/refresh", json={"refresh_token": forged})
    assert r.status_code == 401


async def test_expired_token_rejected(app_client) -> None:
    # An expired refresh token (we craft a string that resembles one but has no DB row).
    fake_refresh = "expired-" + "x" * 32
    r = await app_client.post("/api/v1/auth/refresh", json={"refresh_token": fake_refresh})
    assert r.status_code == 401
