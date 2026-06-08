"""Security: password policy enforces all NIST SP 800-63B-4 §5.1.1.2 rules."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "libs" / "osint-common") not in sys.path:
    sys.path.insert(0, str(_ROOT / "libs" / "osint-common"))

import pytest

from osint_common.validators.password import (
    MAX_LENGTH,
    MIN_LENGTH,
    check_password,
)

pytestmark = pytest.mark.security


def test_min_length_is_at_least_nist_floor() -> None:
    """NIST §5.1.1.2 — minimum length ≥ 8. We're stricter (12)."""
    assert MIN_LENGTH >= 8


def test_max_length_allows_long_passphrases() -> None:
    """NIST §5.1.1.2 — verifier MUST allow ≥ 64 characters."""
    assert MAX_LENGTH >= 64


@pytest.mark.asyncio
async def test_common_password_rejected() -> None:
    result = await check_password("password1234")
    assert not result.ok


@pytest.mark.asyncio
async def test_passphrase_accepted() -> None:
    result = await check_password("c0rrect-horse-battery-staple-extra")
    assert result.ok


@pytest.mark.asyncio
async def test_email_similar_rejected() -> None:
    result = await check_password("alicepassword", email="alice@example.com")
    assert not result.ok


@pytest.mark.asyncio
async def test_keyboard_pattern_rejected() -> None:
    result = await check_password("qwerty12345!")
    assert not result.ok
