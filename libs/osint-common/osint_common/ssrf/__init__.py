"""SSRF (Server-Side Request Forgery) protection — CRITICAL for an OSINT platform.

We make a LOT of outbound HTTP requests on behalf of users (resolve domains,
fetch WHOIS, scrape leaks, etc.). Without SSRF protection an attacker can
trick us into hitting internal services or cloud metadata endpoints.

This module:
- Validates URLs before any outbound request.
- Forces DNS resolution and rejects IPs in private/reserved ranges (incl.
  cloud metadata `169.254.169.254`).
- Allows ONLY `https://` (no `file://`, `gopher://`, `ftp://`, `data://`...).
- Re-checks at every redirect (so an attacker can't redirect 200->private).
- Optionally restricts to an allowlist of domains (e.g. trusted OSINT sources).

Use `SafeHTTPClient` for ALL outbound calls in OSINT scanning code.

Refs:
- OWASP API Security Top 10 (2023) — API7 SSRF
- OWASP SSRF Prevention Cheat Sheet
"""

from osint_common.ssrf.client import SafeHTTPClient, SSRFBlockedError
from osint_common.ssrf.validator import (
    PRIVATE_NETWORKS,
    SSRFValidationError,
    validate_url_no_ssrf,
)

__all__ = [
    "PRIVATE_NETWORKS",
    "SSRFBlockedError",
    "SSRFValidationError",
    "SafeHTTPClient",
    "validate_url_no_ssrf",
]
