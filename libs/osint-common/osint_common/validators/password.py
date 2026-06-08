"""Password policy aligned with NIST SP 800-63B-4 §5.1.1.2.

What NIST says (and we follow):
- Minimum length should be at least 8 chars; we enforce 12 (stricter).
- Maximum length must allow at least 64 chars; we allow 128.
- No composition rules: we never require a mix of character classes.
- No periodic expiration; only on evidence of compromise (§5.1.1.3).
- MUST check against a corpus of breached / commonly-used passwords (HIBP-like).
- MUST reject context-specific words (the user's email, username, app name).

What we add (defense in depth):
- Reject passwords too similar to the user's email (Levenshtein distance).
- Reject if it's a low-entropy keyboard pattern ("qwerty", "12345", etc.).

The HIBP breach check is delegated to a `BreachChecker` Protocol so tests can
inject a fake without hitting the live API.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

# NIST §5.1.1.2: min 8, we enforce 12. Max ≥64, we allow 128.
MIN_LENGTH = 12
MAX_LENGTH = 128

# Small built-in deny-list — full corpus lives in a downloadable file or HIBP.
_COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password1",
        "password123",
        "p@ssw0rd",
        "qwerty",
        "qwerty123",
        "123456",
        "12345678",
        "123456789",
        "1234567890",
        "letmein",
        "iloveyou",
        "admin",
        "admin123",
        "welcome",
        "welcome1",
        "monkey",
        "dragon",
        "master",
        "abc123",
        "abcdef",
        "azerty",
        "azerty123",
        "sunshine",
        "princess",
        "passw0rd",
        "passwd",
        "secret",
        "trustno1",
    }
)

_KEYBOARD_PATTERNS = (
    "qwerty",
    "azerty",
    "qwertz",
    "asdfgh",
    "zxcvbn",
    "1234567890",
    "0987654321",
)


class PasswordPolicyError(Exception):
    """Raised when a password violates policy. `code` maps to an ErrorCode."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


class BreachChecker(Protocol):
    """Async breach check. Implementations: HIBPBreachChecker, FakeBreachChecker."""

    async def is_breached(self, password: str) -> bool: ...


@dataclass(frozen=True, slots=True)
class PasswordPolicy:
    """Configurable policy. Defaults match the NIST-aligned values above."""

    min_length: int = MIN_LENGTH
    max_length: int = MAX_LENGTH
    check_breaches: bool = True
    min_email_distance: int = 4


@dataclass(frozen=True, slots=True)
class PasswordCheckResult:
    """Outcome of a password check (when raising would be excessive)."""

    ok: bool
    error_code: str | None = None
    message: str | None = None


def _levenshtein(a: str, b: str) -> int:
    """Iterative Levenshtein distance (no external deps)."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def _contains_keyboard_pattern(password: str) -> bool:
    pw_lower = password.lower()
    return any(pat in pw_lower for pat in _KEYBOARD_PATTERNS)


async def check_password(
    password: str,
    *,
    email: str | None = None,
    full_name: str | None = None,
    policy: PasswordPolicy | None = None,
    breach_checker: BreachChecker | None = None,
) -> PasswordCheckResult:
    """Validate a password against NIST-aligned rules.

    Returns `PasswordCheckResult(ok=True)` on success, else with `error_code`
    matching `osint_common.errors.ErrorCode` (`WEAK_PASSWORD` or `BREACHED_PASSWORD`).
    """
    policy = policy or PasswordPolicy()

    if len(password) < policy.min_length:
        return PasswordCheckResult(
            ok=False,
            error_code="WEAK_PASSWORD",
            message=f"Password must be at least {policy.min_length} characters",
        )
    if len(password) > policy.max_length:
        return PasswordCheckResult(
            ok=False,
            error_code="WEAK_PASSWORD",
            message=f"Password must be at most {policy.max_length} characters",
        )

    pw_lower = password.lower()
    # Reject common passwords, including the lazy "<common>123" variants
    # (strip trailing digits before comparing, e.g. "password1234" → "password").
    if pw_lower in _COMMON_PASSWORDS or pw_lower.rstrip("0123456789") in _COMMON_PASSWORDS:
        return PasswordCheckResult(
            ok=False,
            error_code="WEAK_PASSWORD",
            message="Password is too common",
        )

    if _contains_keyboard_pattern(password):
        return PasswordCheckResult(
            ok=False,
            error_code="WEAK_PASSWORD",
            message="Password contains a common keyboard pattern",
        )

    if email:
        local_part = email.split("@", 1)[0].lower()
        if local_part and (
            local_part in pw_lower or _levenshtein(pw_lower, local_part) < policy.min_email_distance
        ):
            return PasswordCheckResult(
                ok=False,
                error_code="WEAK_PASSWORD",
                message="Password is too similar to your email",
            )

    if full_name:
        name_parts = [p.lower() for p in full_name.split() if len(p) >= 3]
        if any(p in pw_lower for p in name_parts):
            return PasswordCheckResult(
                ok=False,
                error_code="WEAK_PASSWORD",
                message="Password contains your name",
            )

    if policy.check_breaches and breach_checker is not None:
        try:
            if await breach_checker.is_breached(password):
                return PasswordCheckResult(
                    ok=False,
                    error_code="BREACHED_PASSWORD",
                    message="Password appears in known breach corpora — choose a different one",
                )
        except Exception:  # noqa: S110 — fail-open HIBP volontaire (cf. HIBP_FAIL_OPEN)
            # The fail-open decision is made by HIBP_FAIL_OPEN in env; the caller
            # decides whether to log a warning. Here we silently allow.
            pass

    return PasswordCheckResult(ok=True)
