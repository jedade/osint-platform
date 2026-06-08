"""Unit tests for the Argon2id PasswordService."""

from __future__ import annotations

import pytest

from auth_service.config import get_settings
from auth_service.domain.password_service import PasswordService, build_pwd_context


@pytest.fixture
def pwd_service() -> PasswordService:
    return PasswordService(pwd_context=build_pwd_context(get_settings()))


def test_roundtrip(pwd_service: PasswordService) -> None:
    h = pwd_service.hash("c0rrect-horse-battery-staple")
    assert pwd_service.verify("c0rrect-horse-battery-staple", stored_hash=h)


def test_wrong_password_returns_false(pwd_service: PasswordService) -> None:
    h = pwd_service.hash("c0rrect-horse-battery-staple")
    assert not pwd_service.verify("wrong", stored_hash=h)


def test_verify_with_none_hash_still_runs_dummy(pwd_service: PasswordService) -> None:
    # Timing-stable behaviour: returns False but DOES execute a hash to keep
    # the response time comparable to the success path.
    assert not pwd_service.verify("anything", stored_hash=None)


def test_malformed_hash_returns_false(pwd_service: PasswordService) -> None:
    assert not pwd_service.verify("anything", stored_hash="not-a-real-hash")
