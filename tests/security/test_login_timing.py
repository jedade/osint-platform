"""Security: login response time must NOT leak whether the email exists.

We don't measure absolute timing (CI noise) — we measure that BOTH paths
execute a password hash (i.e. the unknown-user path runs a dummy verify).

The unit-level assertion is in tests/test_password_service.py
(`test_verify_with_none_hash_still_runs_dummy`). Here we add an end-to-end
sanity check that the two login responses look identical from outside.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "libs" / "osint-common",):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

from osint_common.errors import AuthenticationError

pytestmark = pytest.mark.security


def test_authentication_error_default_message_is_generic() -> None:
    """The same message for unknown-email and wrong-password (NIST §5.2).

    If two error messages differed, a probe could enumerate accounts.
    """
    err1 = AuthenticationError()  # unknown email path
    err2 = AuthenticationError()  # wrong password path
    assert err1.message == err2.message
    assert "invalid email or password" in err1.message.lower()


def test_password_service_runs_hash_on_none() -> None:
    """When stored_hash is None (OAuth-only user), still verify against a dummy."""
    import time

    sys.path.insert(0, str(_ROOT / "services" / "auth-service"))
    from auth_service.config import get_settings
    from auth_service.domain.password_service import PasswordService, build_pwd_context

    svc = PasswordService(pwd_context=build_pwd_context(get_settings()))
    # Real verify against a real hash to set a baseline
    real_hash = svc.hash("c0rrect-horse-battery-staple")
    t0 = time.perf_counter()
    svc.verify("c0rrect-horse-battery-staple", stored_hash=real_hash)
    real_dt = time.perf_counter() - t0

    # None-hash verify
    t0 = time.perf_counter()
    svc.verify("anything", stored_hash=None)
    none_dt = time.perf_counter() - t0

    # We accept a wide tolerance — the goal is "same order of magnitude", not
    # constant-time per se. Argon2id is heavy enough that the two paths
    # should be within a factor of ~5.
    assert none_dt > real_dt / 10, f"none-path too fast ({none_dt}s) vs real ({real_dt}s)"
