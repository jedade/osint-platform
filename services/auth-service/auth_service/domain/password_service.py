"""Password hashing + verification with Argon2id (NIST §5.1.1.2, ASVS V6.2).

Why Argon2id:
- Memory-hard → resists GPU/ASIC brute force.
- "id" variant resists side-channel + GPU attacks at the cost of being
  marginally slower than -i.

Parameters: t=3, m=64MiB, p=4. Adjustable via Settings to match host capacity
(but keep ≥ NIST minimum: 19 MiB, t=2 — we exceed both).
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from passlib.context import CryptContext

from auth_service.config import Settings


def build_pwd_context(settings: Settings) -> CryptContext:
    return CryptContext(
        schemes=["argon2"],
        deprecated="auto",
        argon2__type="ID",
        argon2__time_cost=settings.ARGON2_TIME_COST,
        argon2__memory_cost=settings.ARGON2_MEMORY_COST,
        argon2__parallelism=settings.ARGON2_PARALLELISM,
    )


@dataclass(slots=True)
class PasswordService:
    """Hash + verify passwords. Inject this via DI so tests can stub it."""

    pwd_context: CryptContext

    def hash(self, plain: str) -> str:
        return self.pwd_context.hash(plain)

    def verify(self, plain: str, *, stored_hash: str | None) -> bool:
        """Constant-time verify. Returns False if `stored_hash` is None (OAuth-only user).

        We always run a dummy verify when `stored_hash` is None to avoid timing
        differences between "user has no password" and "wrong password".
        """
        if stored_hash is None:
            # Run a verify against a known-bad hash so timing is comparable.
            self.pwd_context.verify(plain, _DUMMY_HASH)
            return False
        try:
            return self.pwd_context.verify(plain, stored_hash)
        except Exception:  # malformed hash, etc.
            return False

    def needs_rehash(self, stored_hash: str) -> bool:
        """True if params have moved on — rehash on next login."""
        return self.pwd_context.needs_update(stored_hash)


# Generated once, kept in code, so the dummy-verify timing is stable.
# This is NOT a real hash for any password used in production.
_DUMMY_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$"
    "QWxpY2VBbGljZUFsaWNl$"
    "TUJzOWQzWWtMTGdZcWZGUFFISDFsRzg2Y0NWb2VyaUR5R2J5VlhHbGZsRQ"
)


def constant_time_compare_passwords(a: str, b: str) -> bool:
    """Compare two ALREADY-HASHED passwords (rarely needed externally)."""
    return hmac.compare_digest(a.encode(), b.encode())
