"""Tests for the NIST-aligned password policy."""

from __future__ import annotations

import pytest

from osint_common.validators.password import (
    PasswordPolicy,
    check_password,
)


class _FakeBreachChecker:
    def __init__(self, breached: set[str]) -> None:
        self._breached = breached

    async def is_breached(self, password: str) -> bool:
        return password in self._breached


@pytest.mark.asyncio
async def test_accepts_strong_password() -> None:
    result = await check_password("c0rrect-horse-battery-staple")
    assert result.ok


@pytest.mark.asyncio
async def test_rejects_too_short() -> None:
    result = await check_password("short")
    assert not result.ok
    assert result.error_code == "WEAK_PASSWORD"


@pytest.mark.asyncio
async def test_rejects_too_long() -> None:
    policy = PasswordPolicy()
    result = await check_password("x" * (policy.max_length + 1))
    assert not result.ok


@pytest.mark.asyncio
async def test_rejects_common_password() -> None:
    result = await check_password("password1234")
    assert not result.ok


@pytest.mark.asyncio
async def test_rejects_keyboard_pattern() -> None:
    result = await check_password("qwerty12345!")
    assert not result.ok


@pytest.mark.asyncio
async def test_rejects_similar_to_email() -> None:
    result = await check_password("alicepassword", email="alice@example.com")
    assert not result.ok


@pytest.mark.asyncio
async def test_rejects_breached() -> None:
    bc = _FakeBreachChecker({"goodlookingpw123!"})
    result = await check_password("goodlookingpw123!", breach_checker=bc)
    assert not result.ok
    assert result.error_code == "BREACHED_PASSWORD"


@pytest.mark.asyncio
async def test_fails_open_on_breach_check_error() -> None:
    class Broken:
        async def is_breached(self, password: str) -> bool:
            raise RuntimeError("HIBP down")

    result = await check_password("c0rrect-horse-battery-staple", breach_checker=Broken())
    assert result.ok  # fail-open by policy
