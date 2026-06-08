"""Integration: refresh-token family rotation + replay detection (ASVS V7.3)."""

from __future__ import annotations

import pytest
from auth_service.db.session import engine
from sqlalchemy import text

pytestmark = pytest.mark.integration


async def _register_login(client) -> dict:
    email = "rotate@example.com"
    pw = "c0rrect-horse-battery-staple"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": pw, "full_name": "X"},
    )
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE credentials SET email_verified_at = NOW() WHERE email = :e"),
            {"e": email},
        )
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()


async def test_refresh_rotates_token_and_invalidates_old(app_client) -> None:
    tokens = await _register_login(app_client)
    refresh_v1 = tokens["refresh_token"]

    r = await app_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_v1})
    assert r.status_code == 200
    refresh_v2 = r.json()["refresh_token"]
    assert refresh_v2 != refresh_v1

    # Old refresh must be revoked now (in DB)
    async with engine.begin() as conn:
        revoked = (
            await conn.execute(
                text("SELECT revoked_at, revoked_reason FROM refresh_tokens WHERE token_hash = :h"),
                {"h": _sha256_hex(refresh_v1)},
            )
        ).first()
    assert revoked is not None
    assert revoked[0] is not None
    assert revoked[1] == "rotated"


async def test_refresh_replay_revokes_entire_family(app_client) -> None:
    """If a revoked refresh is presented again, the WHOLE family is torched."""
    tokens = await _register_login(app_client)
    refresh_v1 = tokens["refresh_token"]

    # First rotation: legitimate
    r1 = await app_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_v1})
    assert r1.status_code == 200
    refresh_v2 = r1.json()["refresh_token"]

    # Replay refresh_v1: should be rejected AND revoke v2 too
    r2 = await app_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_v1})
    assert r2.status_code == 401

    # Now v2 must also be unusable
    r3 = await app_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_v2})
    assert r3.status_code == 401


def _sha256_hex(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()
