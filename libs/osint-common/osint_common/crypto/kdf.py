"""Key derivation using HKDF-SHA-256.

We derive per-field-category keys from a single 256-bit master key so that a
compromise of one derived key does not compromise the others, and so we can
rotate the master without re-encrypting every field at once (rotate in place
by re-deriving with the new master + re-encrypting field-by-field).
"""

from __future__ import annotations

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_KEY_LEN = 32  # AES-256


def derive_field_key(master_key: bytes, purpose: str, *, salt: bytes | None = None) -> bytes:
    """Derive a 256-bit key for a given purpose.

    Args:
        master_key: 32-byte master (from secrets manager / Vault).
        purpose: stable string identifying the field category, e.g.
            "oauth_access_token", "oauth_refresh_token", "jwt_private_key",
            "mfa_secret".
        salt: optional salt; defaults to None (HKDF uses zeros).

    Returns:
        32 bytes of derived key.
    """
    if len(master_key) != _KEY_LEN:
        raise ValueError(f"master_key must be {_KEY_LEN} bytes, got {len(master_key)}")
    if not purpose:
        raise ValueError("purpose must be non-empty")

    return HKDF(
        algorithm=hashes.SHA256(),
        length=_KEY_LEN,
        salt=salt,
        info=f"osint-platform/field-key/{purpose}".encode(),
    ).derive(master_key)
