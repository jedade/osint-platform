"""Cryptographic primitives — wraps `cryptography` and `secrets`.

NO custom crypto. Every function here delegates to vetted libraries.

Exposes:
- `FieldCipher`: AES-256-GCM field encryption with per-record nonces.
- `derive_field_key`: HKDF-SHA-256 derivation from a master key.
- `constant_time_compare`: timing-safe equality.
- `random_token`: CSPRNG token generator.
- `sha256_hex`: SHA-256 hex digest.
"""

from osint_common.crypto.cipher import FieldCipher, decrypt_field, encrypt_field
from osint_common.crypto.helpers import (
    constant_time_compare,
    random_token,
    sha256_bytes,
    sha256_hex,
)
from osint_common.crypto.kdf import derive_field_key

__all__ = [
    "FieldCipher",
    "constant_time_compare",
    "decrypt_field",
    "derive_field_key",
    "encrypt_field",
    "random_token",
    "sha256_bytes",
    "sha256_hex",
]
