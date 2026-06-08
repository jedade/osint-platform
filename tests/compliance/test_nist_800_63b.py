"""Direct assertions against NIST SP 800-63B-4 — AAL2 controls.

Each test cites the section it verifies. Failures here mean we drifted out of
compliance with the standard, not just a code regression.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "libs" / "osint-common", _ROOT / "services" / "auth-service"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

pytestmark = pytest.mark.compliance


def test_nist_5_1_1_2_min_length_ge_8() -> None:
    """NIST 800-63B-4 §5.1.1.2 — memorized secrets MUST be ≥ 8 chars."""
    from osint_common.validators.password import MIN_LENGTH

    assert MIN_LENGTH >= 8


def test_nist_5_1_1_2_max_length_ge_64() -> None:
    """NIST 800-63B-4 §5.1.1.2 — verifiers MUST allow ≥ 64 chars."""
    from osint_common.validators.password import MAX_LENGTH

    assert MAX_LENGTH >= 64


def test_nist_5_1_1_2_no_composition_rules() -> None:
    """NIST 800-63B-4 §5.1.1.2 — verifiers SHOULD NOT require composition rules.

    We rely on the policy code containing no upper/digit/symbol counting.
    """
    from osint_common.validators import password as p

    # No regex anywhere requiring a class of characters in the password policy
    src = (Path(p.__file__)).read_text()
    for forbidden in ("[A-Z]", "[0-9]", "must contain"):
        assert forbidden not in src, (
            f"password.py contains a composition-rule pattern '{forbidden}', "
            "which violates NIST §5.1.1.2."
        )


@pytest.mark.asyncio
async def test_nist_5_1_1_2_breach_check_supported() -> None:
    """NIST 800-63B-4 §5.1.1.2 — verifier MUST check against breach corpora."""
    from osint_common.validators.password import PasswordPolicy, check_password

    class _AlwaysBreached:
        async def is_breached(self, _: str) -> bool:
            return True

    result = await check_password(
        "c0rrect-horse-battery-staple",
        policy=PasswordPolicy(check_breaches=True),
        breach_checker=_AlwaysBreached(),
    )
    assert not result.ok
    assert result.error_code == "BREACHED_PASSWORD"


def test_nist_5_1_3_3_mfa_otp_max_10_min() -> None:
    """NIST 800-63B-4 §5.1.3.3 — OOB secret SHALL be valid ≤ 10 minutes."""
    from auth_service.config import get_settings

    assert get_settings().JWT_MFA_CHALLENGE_TTL_SECONDS <= 600


def test_nist_5_2_2_rate_limit_lockout_threshold_le_100() -> None:
    """NIST 800-63B-4 §5.2.2 — max 100 consecutive failed attempts before locking."""
    from auth_service.config import get_settings

    # We're stricter (5 → 15 min, 10 → 1h, 20 → 24h) — must be ≤ 100.
    assert get_settings().LOCKOUT_THRESHOLD <= 100


def test_nist_7_2_reauth_within_12h_for_aal2() -> None:
    """NIST 800-63B-4 §7.2 — AAL2 sessions SHALL require reauth ≤ 12 hours."""
    from auth_service.config import get_settings

    assert get_settings().SESSION_REAUTH_REQUIRED_AFTER_HOURS <= 12


def test_aal2_amr_otp_present_for_mfa() -> None:
    """When MFA email is used, the issued JWT MUST list 'otp' in `amr`."""
    # We can't fully verify without integration boot, but we can grep the source.
    code = (
        Path(_ROOT / "services" / "auth-service" / "auth_service" / "api" / "mfa.py")
    ).read_text()
    assert 'amr=["pwd", "otp"]' in code
