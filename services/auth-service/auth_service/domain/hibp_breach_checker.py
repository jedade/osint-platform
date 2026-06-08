"""HaveIBeenPwned k-anonymity breach checker (NIST §5.1.1.2).

We send only the first 5 hex chars of the SHA-1 hash of the password and
compare the returned suffix list locally. The full password never leaves us.

Fail-open is the default (configurable): if HIBP is unreachable, we allow the
password and emit a warning. This is a deliberate trade-off — refusing on
upstream outage would block legitimate registrations indefinitely.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import httpx
import structlog

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class HIBPBreachChecker:
    timeout_seconds: float = 3.0
    fail_open: bool = True
    base_url: str = "https://api.pwnedpasswords.com/range/"
    user_agent: str = "osint-platform-auth/1.0"

    async def is_breached(self, password: str) -> bool:
        """Return True if the password appears in HIBP."""
        sha1 = hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
        prefix, suffix = sha1[:5], sha1[5:]
        url = f"{self.base_url}{prefix}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.get(
                    url,
                    headers={"User-Agent": self.user_agent, "Add-Padding": "true"},
                )
                response.raise_for_status()
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            if self.fail_open:
                logger.warning("hibp_unreachable_failing_open", error=str(exc))
                return False
            raise

        for line in response.text.splitlines():
            row_suffix, _, _count = line.partition(":")
            if row_suffix.strip() == suffix:
                return True
        return False
