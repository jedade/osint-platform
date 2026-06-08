"""Unit tests for MFA helpers (code generation is pure, no DB needed)."""

from __future__ import annotations

import re

from auth_service.domain.mfa_service import _generate_code  # noqa: PLC2701


def test_code_format() -> None:
    for _ in range(50):
        c = _generate_code(6)
        assert re.fullmatch(r"\d{6}", c)


def test_code_distribution_not_obviously_biased() -> None:
    seen = {_generate_code(6) for _ in range(200)}
    # 200 samples in a 1M space: collisions are theoretically possible but
    # very rare; we just want to confirm we're not stuck on a single value.
    assert len(seen) > 150
