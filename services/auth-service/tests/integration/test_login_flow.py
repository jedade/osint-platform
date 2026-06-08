"""Integration: login happy path + failure modes (NIST §5.2.2, ASVS V6)."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from auth_service.db.session import engine

pytestmark = pytest.mark.integration


async def _register_and_verify(client, email: str, password: str) -> None:
    """Helper: register + manually mark email verified (no SMTP in tests)."""
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "X"},
    )
    assert response.status_code == 201, response.text
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE credentials SET email_verified_at = NOW() WHERE email = :e"),
            {"e": email},
        )


async def test_login_happy_path_returns_aal1(app_client) -> None:
    email = "alice@example.com"
    pw = "c0rrect-horse-battery-staple"
    await _register_and_verify(app_client, email, pw)
    r = await app_client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["aal"] == "AAL1"


async def test_login_wrong_password_returns_401_generic(app_client) -> None:
    email = "bob@example.com"
    await _register_and_verify(app_client, email, "c0rrect-horse-battery-staple")
    r = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "WrongPassword123!"}
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_login_unknown_email_returns_same_message(app_client) -> None:
    """Anti-enumeration: response shape MUST be identical to wrong-password."""
    r = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "ghost@example.com", "password": "anything-but-real"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_login_unverified_email_refused(app_client) -> None:
    r = await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "unverified@example.com",
            "password": "c0rrect-horse-battery-staple",
            "full_name": "X",
        },
    )
    assert r.status_code == 201
    r = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "unverified@example.com", "password": "c0rrect-horse-battery-staple"},
    )
    assert r.status_code == 401  # email not verified


async def test_login_progressive_lockout_after_5_failures(app_client) -> None:
    """NIST §5.2.2 — after 5 consecutive failures the account is locked."""
    email = "lockme@example.com"
    pw = "c0rrect-horse-battery-staple"
    await _register_and_verify(app_client, email, pw)

    # Hit wrong-password 5 times
    for _ in range(5):
        await app_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "wrong-pass-xx"}
        )

    # Even the correct password is now refused
    r = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": pw}
    )
    assert r.status_code == 401
    # Confirm the lock was set on the row
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                text("SELECT is_locked, failed_attempts FROM credentials WHERE email = :e"),
                {"e": email},
            )
        ).first()
    assert row is not None
    is_locked, attempts = row
    assert is_locked is True
    assert attempts >= 5
