"""Reusable input validators.

Compliance:
- Password policy follows NIST SP 800-63B-4 §5.1.1.2 — see `password.py`.
- Email validation uses the `email-validator` library (RFC 5322 + DNS MX hint).
"""

from osint_common.validators.email_addr import normalize_email, validate_email_address
from osint_common.validators.password import (
    PasswordCheckResult,
    PasswordPolicy,
    PasswordPolicyError,
    check_password,
)

__all__ = [
    "PasswordCheckResult",
    "PasswordPolicy",
    "PasswordPolicyError",
    "check_password",
    "normalize_email",
    "validate_email_address",
]
