"""Unit tests for the progressive lockout schedule (NIST §5.2.2)."""

from __future__ import annotations

from auth_service.config import get_settings
from auth_service.db.models import Credentials
from auth_service.domain.lockout_service import LockoutService


def _creds(failed: int) -> Credentials:
    c = Credentials.__new__(Credentials)
    c.failed_attempts = failed
    return c


def test_no_lock_below_threshold() -> None:
    s = LockoutService(settings=get_settings())
    assert s.decide_after_failure(_creds(failed=0)).lock_for_minutes is None
    assert s.decide_after_failure(_creds(failed=3)).lock_for_minutes is None  # 4th attempt


def test_15min_lock_at_threshold() -> None:
    s = LockoutService(settings=get_settings())
    decision = s.decide_after_failure(_creds(failed=4))  # this is the 5th attempt
    assert decision.lock_for_minutes == 15


def test_1h_lock_at_ten() -> None:
    s = LockoutService(settings=get_settings())
    decision = s.decide_after_failure(_creds(failed=9))  # this is the 10th attempt
    assert decision.lock_for_minutes == 60


def test_24h_lock_at_twenty() -> None:
    s = LockoutService(settings=get_settings())
    decision = s.decide_after_failure(_creds(failed=19))  # this is the 20th attempt
    assert decision.lock_for_minutes == 1440
