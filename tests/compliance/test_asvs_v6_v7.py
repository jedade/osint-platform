"""ASVS V6 (Auth) + V7 (Session) direct assertions."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "libs" / "osint-common", _ROOT / "services" / "auth-service"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

pytestmark = pytest.mark.compliance


def test_asvs_v6_2_argon2id_used() -> None:
    """ASVS V6.2.1 — password storage MUST use a memory-hard KDF (Argon2id)."""
    from auth_service.config import get_settings
    from auth_service.domain.password_service import build_pwd_context

    ctx = build_pwd_context(get_settings())
    assert "argon2" in ctx.schemes()


def test_asvs_v6_2_argon2id_params_meet_minimum() -> None:
    """ASVS V6.2 — Argon2id MUST have m ≥ 19 MiB, t ≥ 2 (NIST-aligned floor)."""
    from auth_service.config import get_settings

    s = get_settings()
    # m_cost is in KiB → 19 MiB = 19456 KiB
    assert s.ARGON2_MEMORY_COST >= 19_456
    assert s.ARGON2_TIME_COST >= 2


def test_asvs_v6_2_5_breach_check_enabled_by_default() -> None:
    """ASVS V6.2.5 — verifier MUST check against breach corpora."""
    from auth_service.config import get_settings

    # HIBP_API_ENABLED defaults True in code
    get_settings()
    # In tests we may override; the default in config.py is True
    src = Path(__import__("auth_service.config", fromlist=[""]).__file__).read_text()
    assert "HIBP_API_ENABLED: bool = True" in src


def test_asvs_v7_1_session_binding_field_present() -> None:
    """ASVS V7.1 — sessions MUST be bindable to a device fingerprint."""
    # The credentials/refresh_tokens schema must carry device_fingerprint
    from auth_service.db.models import ActiveSession, RefreshToken

    assert hasattr(RefreshToken, "device_fingerprint")
    assert hasattr(ActiveSession, "device_fingerprint")


def test_asvs_v7_2_absolute_timeout_le_24h() -> None:
    """ASVS V7.2 — absolute session timeout ≤ 24h."""
    from auth_service.config import get_settings

    assert get_settings().SESSION_ABSOLUTE_TIMEOUT_HOURS <= 24


def test_asvs_v7_3_refresh_token_revocation_chain_exists() -> None:
    """ASVS V7.3 — server-side termination via refresh-token family revocation."""
    from auth_service.db.models import RefreshToken

    # family_id + replaced_by_id + revoked_at + revoked_reason are all present
    for col in ("family_id", "replaced_by_id", "revoked_at", "revoked_reason"):
        assert hasattr(RefreshToken, col), f"refresh_tokens.{col} missing"


def test_asvs_v9_1_jwt_alg_allowlist_strict() -> None:
    """ASVS V9.1 — JWT verifiers MUST only accept the explicit algorithm allowlist."""
    from auth_service.domain.jwt_service import ALLOWED_ALGS

    assert ALLOWED_ALGS == ("RS256",), (
        f"Unexpected JWT algorithms in allowlist: {ALLOWED_ALGS} — V9.1 risk"
    )


def test_asvs_v11_keys_rotated_periodically() -> None:
    """ASVS V11.1 — JWT signing keys SHALL be rotated periodically."""
    # The constant `KEY_ROTATE_AT_DAYS` documents the rotation cadence.
    from auth_service.domain.jwt_service import KEY_LIFETIME_DAYS, KEY_ROTATE_AT_DAYS

    assert KEY_LIFETIME_DAYS > KEY_ROTATE_AT_DAYS  # grace period for old tokens
    assert KEY_ROTATE_AT_DAYS <= 180
