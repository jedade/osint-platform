"""Account lockout after consecutive failed logins (NIST §5.2.2).

Progressive lockout schedule (defense in depth on top of rate limits):
- 1-4 failures: no lock.
- 5-9 failures: 15 min lock.
- 10-19 failures: 1 hour lock.
- 20+ failures: 24 hour lock.

This is server-state driven, not just request-driven, so it survives across
IPs and devices.
"""

from __future__ import annotations

from dataclasses import dataclass

from auth_service.config import Settings
from auth_service.db.models import Credentials


@dataclass(slots=True)
class LockoutDecision:
    """What to do after a failed attempt."""

    lock_for_minutes: int | None
    reason: str


@dataclass(slots=True)
class LockoutService:
    settings: Settings

    def decide_after_failure(self, credentials: Credentials) -> LockoutDecision:
        """Inspect the current failed_attempts counter and decide lock duration."""
        # +1 because the caller hasn't incremented yet
        attempts = (credentials.failed_attempts or 0) + 1

        if attempts >= 20:
            return LockoutDecision(self.settings.LOCKOUT_DURATION_24H, "many_failures_24h")
        if attempts >= 10:
            return LockoutDecision(self.settings.LOCKOUT_DURATION_1H, "many_failures_1h")
        if attempts >= self.settings.LOCKOUT_THRESHOLD:
            return LockoutDecision(self.settings.LOCKOUT_DURATION_15MIN, "failed_attempts")
        return LockoutDecision(None, "failed_attempts")
