"""AES-256-GCM field encryption with associated data binding.

Why GCM:
- Authenticated encryption (integrity + confidentiality in one primitive).
- Nonce-based; per-message nonce required.

Why per-field keys (derived from a master via HKDF):
- Compromise of one field's key does not compromise others.
- Master key can be rotated without re-encrypting every field at once.

Storage format (when serializing for the DB):
    base64(nonce || ciphertext_with_tag)

Associated data:
- Bind ciphertext to a context (e.g., "user:{user_id}:oauth_access_token").
- Prevents an attacker from swapping ciphertexts between rows.
"""

from __future__ import annotations

import base64
import secrets
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# AES-GCM standard nonce length (NIST SP 800-38D §8.2.1).
_NONCE_LEN = 12
# AES-256.
_KEY_LEN = 32


@dataclass(frozen=True, slots=True)
class FieldCipher:
    """AES-256-GCM cipher bound to a specific 256-bit key.

    Use `derive_field_key()` from a master key per field-category.
    """

    key: bytes

    def __post_init__(self) -> None:
        if len(self.key) != _KEY_LEN:
            raise ValueError(f"AES-256-GCM key must be {_KEY_LEN} bytes, got {len(self.key)}")

    def encrypt(self, plaintext: bytes, associated_data: bytes = b"") -> str:
        """Encrypt and return a base64 string containing `nonce || ct || tag`."""
        nonce = secrets.token_bytes(_NONCE_LEN)
        ct = AESGCM(self.key).encrypt(nonce, plaintext, associated_data)
        return base64.urlsafe_b64encode(nonce + ct).decode("ascii")

    def decrypt(self, encoded: str, associated_data: bytes = b"") -> bytes:
        """Decrypt the base64 string produced by `encrypt`. Raises on tamper."""
        raw = base64.urlsafe_b64decode(encoded.encode("ascii"))
        if len(raw) < _NONCE_LEN + 16:  # nonce + min tag size
            raise ValueError("Ciphertext too short")
        nonce, ct = raw[:_NONCE_LEN], raw[_NONCE_LEN:]
        return AESGCM(self.key).decrypt(nonce, ct, associated_data)

    def encrypt_str(self, plaintext: str, associated_data: bytes = b"") -> str:
        return self.encrypt(plaintext.encode("utf-8"), associated_data)

    def decrypt_str(self, encoded: str, associated_data: bytes = b"") -> str:
        return self.decrypt(encoded, associated_data).decode("utf-8")


def encrypt_field(key: bytes, plaintext: bytes, associated_data: bytes = b"") -> str:
    """One-shot helper when you don't keep a `FieldCipher` instance."""
    return FieldCipher(key).encrypt(plaintext, associated_data)


def decrypt_field(key: bytes, encoded: str, associated_data: bytes = b"") -> bytes:
    """One-shot helper inverse of `encrypt_field`."""
    return FieldCipher(key).decrypt(encoded, associated_data)
