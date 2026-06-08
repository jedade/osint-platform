"""DTO validation tests — strict mode + mass-assignment guards (API3)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from auth_service.dtos.login import LoginRequest
from auth_service.dtos.register import RegisterRequest


def test_register_rejects_unknown_fields() -> None:
    # API3 — mass assignment: even if the client sends is_platform_admin, it's
    # rejected by the schema, never silently accepted.
    with pytest.raises(ValidationError):
        RegisterRequest(
            email="a@b.com",
            password="c0rrect-horse-battery-staple",
            full_name="A",
            is_platform_admin=True,  # forbidden
        )


def test_register_rejects_short_password() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(email="a@b.com", password="short", full_name="A")


def test_login_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        LoginRequest(email="a@b.com", password="x" * 12, role="owner")  # noqa
