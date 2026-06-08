"""Generate an initial RS256 JWT signing keypair.

The private key is encrypted with the field-encryption master key (HKDF-derived
"jwt_private_key" purpose) and stored as a base64 blob suitable for insertion
into the `jwt_keys` table at first boot.

Usage:
    uv run python scripts/generate_jwt_keys.py [--out keys.json]

This script is meant for first-time bootstrap. Routine rotation is done by
`scripts/rotate_jwt_keys.py` (Phase 2), which runs inside the auth-service.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

# Allow running with `uv run` from repo root without installing the lib
sys.path.insert(0, str(Path(__file__).parent.parent / "libs" / "osint-common"))

from osint_common.crypto import FieldCipher, derive_field_key  # noqa: E402


def generate_keypair(bits: int = 2048) -> tuple[bytes, bytes]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bits", type=int, default=2048)
    parser.add_argument("--validity-days", type=int, default=120)  # 90 days active + 30 grace
    parser.add_argument("--out", type=Path, default=Path("jwt_keys_bootstrap.json"))
    args = parser.parse_args()

    master_b64 = os.environ.get("FIELD_ENCRYPTION_MASTER_KEY")
    if not master_b64:
        print("ERROR: FIELD_ENCRYPTION_MASTER_KEY env var is required", file=sys.stderr)
        sys.exit(2)
    # Tolerate base64 with or without padding
    master_b64_padded = master_b64 + "=" * (-len(master_b64) % 4)
    master = base64.urlsafe_b64decode(master_b64_padded.encode("ascii"))
    if len(master) != 32:
        print(f"ERROR: master key must decode to 32 bytes, got {len(master)}", file=sys.stderr)
        sys.exit(2)

    derived = derive_field_key(master, "jwt_private_key")
    cipher = FieldCipher(derived)

    private_pem, public_pem = generate_keypair(args.bits)

    kid = secrets.token_hex(8)
    encrypted_private = cipher.encrypt(private_pem, associated_data=f"kid:{kid}".encode())

    now = datetime.now(timezone.utc)
    record = {
        "id": str(uuid.uuid4()),
        "kid": kid,
        "algorithm": "RS256",
        "public_key": public_pem.decode(),
        "private_key_enc": encrypted_private,
        "is_active": True,
        "activated_at": now.isoformat(),
        "expires_at": (now + timedelta(days=args.validity_days)).isoformat(),
    }

    args.out.write_text(json.dumps(record, indent=2))
    args.out.chmod(0o600)
    print(f"✓ wrote {args.out} (kid={kid})")
    print("  Load into the `jwt_keys` table of `auth_db` at first boot.")


if __name__ == "__main__":
    main()
