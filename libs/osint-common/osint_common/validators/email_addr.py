"""Email validation + normalization.

Three layers, applied in order at /auth/register:
1. RFC 5322 parse + length cap (cheap, no I/O).
2. Disposable-domain blocklist (cheap, in-memory).
3. MX record check (one DNS lookup; skip in tests via `check_deliverability=False`).

We surface distinct exceptions per layer so the route can map them to specific
error codes (and the SPA can show targeted messaging).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from email_validator import EmailNotValidError, validate_email


class EmailValidationError(ValueError):
    """Raised on RFC/length failures or unreachable domains (no MX)."""


class DisposableEmailRejectedError(EmailValidationError):
    """Domain is on the disposable-email blocklist."""


# Always-blocked domains. The YAML loader extends this with curated lists at
# import time; keeping a hard-coded seed means the validator still bites
# something useful even if the YAML is missing or empty.
_HARDCODED_BLOCKLIST: frozenset[str] = frozenset(
    {
        "mailinator.com",
        "yopmail.com",
        "tempmail.com",
        "guerrillamail.com",
        "10minutemail.com",
        "throwaway.email",
        "trashmail.com",
        "sharklasers.com",
        "getnada.com",
        "maildrop.cc",
        "dispostable.com",
        "fakeinbox.com",
        "mailcatch.com",
        "tempr.email",
        "spamgourmet.com",
        "mintemail.com",
    }
)


@lru_cache(maxsize=1)
def _load_disposable_blocklist() -> frozenset[str]:
    """Loads `validators/disposable_emails.yaml` from this package, merges with
    the hardcoded seed. Cached for process lifetime — list updates require
    a service restart, which is fine for a security control of this kind."""
    here = Path(__file__).parent
    yaml_path = here / "disposable_emails.yaml"
    extra: set[str] = set()
    if yaml_path.exists():
        try:
            import yaml  # PyYAML — already in deps

            with yaml_path.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            for d in data.get("domains", []):
                if isinstance(d, str):
                    extra.add(d.strip().lower())
        except Exception:
            # Bad YAML must not break registration — log and fall back to seed.
            import structlog

            structlog.get_logger(__name__).warning(
                "disposable_blocklist_load_failed",
                path=str(yaml_path),
            )
    return _HARDCODED_BLOCKLIST | frozenset(extra)


def _domain_of(email: str) -> str:
    return email.rsplit("@", 1)[1].lower() if "@" in email else ""


def is_disposable_domain(email: str) -> bool:
    return _domain_of(email) in _load_disposable_blocklist()


def validate_email_address(
    email: str,
    *,
    check_deliverability: bool = False,
    reject_disposable: bool = True,
) -> str:
    """Return the normalized email or raise.

    Args:
        check_deliverability: do an MX lookup (one DNS query). Off in tests.
        reject_disposable: enforce the blocklist (off would be unusual).

    Raises:
        DisposableEmailRejectedError: domain on blocklist.
        EmailValidationError: RFC parse failure, length, or no MX records.
    """
    if not email or len(email) > 254:  # RFC 5321 SMTP max
        raise EmailValidationError("invalid email")
    try:
        result = validate_email(email, check_deliverability=check_deliverability)
    except EmailNotValidError as e:
        # `email-validator` lumps "no MX records" into EmailNotValidError;
        # we re-raise as EmailValidationError so the route can map to a
        # 422 EMAIL_NOT_DELIVERABLE without exposing the underlying lib.
        raise EmailValidationError(str(e)) from e
    normalized = result.normalized
    if reject_disposable and is_disposable_domain(normalized):
        raise DisposableEmailRejectedError("disposable email domains are not allowed for sign-up")
    return normalized


def normalize_email(email: str) -> str:
    """Cheap normalization without network — lowercases the domain only."""
    if "@" not in email:
        raise EmailValidationError("missing @")
    local, domain = email.rsplit("@", 1)
    return f"{local}@{domain.lower()}"
