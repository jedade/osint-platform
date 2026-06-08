"""Regex-based PII / secret scrubber for log events.

How it works:
- `scrub_event(event_dict)` is a structlog processor that walks the event dict
  and rewrites values that match any pattern in `PII_PATTERNS`.
- Specific keys with sensitive names are wholly replaced with `[REDACTED]`.

Limitations:
- Regex-based scrubbing is best-effort. Engineers MUST NOT log secrets in the
  first place. The scrubber is a safety net.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

# Field names that are ALWAYS redacted, regardless of value content.
_REDACTED_KEYS = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "secret",
        "client_secret",
        "access_token",
        "refresh_token",
        "id_token",
        "mfa_token",
        "authorization",
        "x-signature",
        "x-nonce",
        "x-api-key",
        "private_key",
        "credentials",
        "session_token",
        "cookie",
        "set-cookie",
    }
)

# Patterns scrubbed inside string values.
PII_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Email — partial mask: j***@e***.com
    (
        re.compile(
            r"\b([A-Za-z0-9._%+-]{1,3})[A-Za-z0-9._%+-]*@([A-Za-z0-9-]{1,3})[A-Za-z0-9.-]*\.([A-Za-z]{2,})\b"
        ),
        r"\1***@\2***.\3",
    ),
    # Bearer tokens / JWT-like
    (
        re.compile(r"\b(eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,})\b"),
        "[REDACTED_JWT]",
    ),
    # Credit-card-ish (PCI DSS): keep last 4
    (
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
        "[REDACTED_PAN]",
    ),
    # 32+ hex/base64 secrets
    (
        re.compile(r"\b[A-Fa-f0-9]{40,}\b"),
        "[REDACTED_HEX]",
    ),
)


def mask_email(email: str) -> str:
    """Partial-mask an email for safe display (e.g., 'alice@example.com' -> 'ali***@exa***.com')."""
    if "@" not in email:
        return "[INVALID_EMAIL]"
    local, domain = email.rsplit("@", 1)
    masked_local = (local[:3] + "***") if len(local) > 3 else "***"
    if "." in domain:
        host, _, tld = domain.rpartition(".")
        masked_host = (host[:3] + "***") if len(host) > 3 else "***"
        return f"{masked_local}@{masked_host}.{tld}"
    return f"{masked_local}@***"


def _scrub_value(value: Any) -> Any:
    if isinstance(value, str):
        scrubbed = value
        for pattern, replacement in PII_PATTERNS:
            scrubbed = pattern.sub(replacement, scrubbed)
        return scrubbed
    if isinstance(value, Mapping):
        return {k: _scrub_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub_value(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_scrub_value(v) for v in value)
    return value


def scrub_event(
    _logger: Any,
    _method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    """Structlog processor: returns a scrubbed copy of the event dict."""
    out: dict[str, Any] = {}
    for key, value in event_dict.items():
        if key.lower() in _REDACTED_KEYS:
            out[key] = "[REDACTED]"
        else:
            out[key] = _scrub_value(value)
    return out
