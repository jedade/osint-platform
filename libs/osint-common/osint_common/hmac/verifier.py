"""HMAC verifier for inbound inter-service requests.

Three checks (defense in depth):
1. Service name in allowlist.
2. Timestamp within window (default ±30s) — limits replay window.
3. Nonce not already used (Redis SETNX with TTL) — blocks replay within the window.
4. Signature matches in constant time.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Protocol

from osint_common.hmac.signer import canonical_string


class InvalidHMACError(Exception):
    """Raised when any HMAC check fails. NEVER expose the reason to the client."""


class NonceStore(Protocol):
    """Abstract nonce tracker so tests can swap Redis for an in-memory dict."""

    async def reserve(self, nonce: str, ttl_seconds: int) -> bool:
        """Return True if the nonce was free (reserved now); False if already used."""
        ...


@dataclass(frozen=True, slots=True)
class HMACVerifier:
    """Verify inbound internal requests."""

    secret: bytes
    allowed_services: frozenset[str]
    nonce_store: NonceStore
    timestamp_window_seconds: int = 30
    nonce_ttl_seconds: int = 60

    async def verify(
        self,
        *,
        method: str,
        path: str,
        body: bytes,
        service_name: str,
        timestamp: str,
        nonce: str,
        signature: str,
    ) -> None:
        # 1. Service allowlist
        if service_name not in self.allowed_services:
            raise InvalidHMACError("service not allowed")

        # 2. Timestamp window
        try:
            ts = int(timestamp)
        except ValueError as e:
            raise InvalidHMACError("invalid timestamp") from e
        now = int(time.time())
        if abs(now - ts) > self.timestamp_window_seconds:
            raise InvalidHMACError("timestamp out of window")

        # 3. Nonce replay (must come BEFORE signature check to avoid replay-amplified DoS)
        if not nonce or len(nonce) < 16:
            raise InvalidHMACError("invalid nonce")
        if not await self.nonce_store.reserve(nonce, self.nonce_ttl_seconds):
            raise InvalidHMACError("nonce replayed")

        # 4. Constant-time signature comparison
        expected = hmac.new(
            self.secret,
            canonical_string(method, path, ts, nonce, body),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise InvalidHMACError("bad signature")
