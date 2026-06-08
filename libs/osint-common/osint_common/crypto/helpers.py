"""Small crypto helpers used across services."""

from __future__ import annotations

import hashlib
import hmac as _hmac
import secrets


def constant_time_compare(a: bytes | str, b: bytes | str) -> bool:
    """Timing-safe equality comparison.

    Always use this when comparing secrets, tokens, hashes, or signatures.
    Naïve `==` leaks timing information when the strings differ in early bytes.
    """
    a_bytes = a.encode("utf-8") if isinstance(a, str) else a
    b_bytes = b.encode("utf-8") if isinstance(b, str) else b
    return _hmac.compare_digest(a_bytes, b_bytes)


def random_token(nbytes: int = 32) -> str:
    """CSPRNG-backed URL-safe token (e.g., for email verification links)."""
    return secrets.token_urlsafe(nbytes)


def sha256_hex(data: bytes | str) -> str:
    """SHA-256 hex digest — used for storing token hashes server-side."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def sha256_bytes(data: bytes | str) -> bytes:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).digest()
