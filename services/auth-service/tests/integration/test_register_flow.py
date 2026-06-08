"""Integration: registration + email verification."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration


async def test_register_creates_credentials_and_emits_outbox(app_client) -> None:
    response = await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "password": "c0rrect-horse-battery-staple",
            "full_name": "Alice Tester",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert "user_id" in body
    # No tokens before email verification
    assert "access_token" not in body

    # Outbox should have a `user.registered` event
    from auth_service.db.session import engine
    from sqlalchemy import text

    async with engine.begin() as conn:
        rows = (
            await conn.execute(text("SELECT event_type FROM outbox_events ORDER BY id"))
        ).fetchall()
    assert any(r[0] == "user.registered" for r in rows)


async def test_register_rejects_weak_password(app_client) -> None:
    response = await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.com",
            "password": "password1234",  # in our deny-list
            "full_name": "Weak Pass",
        },
    )
    assert response.status_code == 400, response.text
    body = response.json()
    assert body["error"]["code"] in ("WEAK_PASSWORD", "VALIDATION_ERROR")


async def test_register_rejects_duplicate_email(app_client) -> None:
    payload = {
        "email": "dup@example.com",
        "password": "c0rrect-horse-battery-staple",
        "full_name": "First",
    }
    r1 = await app_client.post("/api/v1/auth/register", json=payload)
    assert r1.status_code == 201
    r2 = await app_client.post("/api/v1/auth/register", json=payload)
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "CONFLICT"


async def test_register_rejects_unknown_fields_api3(app_client) -> None:
    """API3 — mass-assignment: even is_platform_admin must be rejected by the schema."""
    response = await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "evil@example.com",
            "password": "c0rrect-horse-battery-staple",
            "full_name": "Evil",
            "is_platform_admin": True,
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
