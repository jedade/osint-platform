"""Base64-encoded 32/64-byte keys for test env wiring.

Generated once per import; deterministic-ish per run. NEVER reuse in production.
"""

from __future__ import annotations

import base64
import os
import secrets


def _b64(nbytes: int) -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(nbytes)).decode().rstrip("=")


# Keep stable across processes within a test session
JWT_MASTER_KEY = os.environ.get("__TEST_JWT_MASTER_KEY") or _b64(32)
FIELD_ENCRYPTION_MASTER_KEY = (
    os.environ.get("__TEST_FIELD_ENCRYPTION_MASTER_KEY") or _b64(32)
)
INTER_SERVICE_HMAC_SECRET = (
    os.environ.get("__TEST_INTER_SERVICE_HMAC_SECRET") or _b64(64)
)


def export_secret_env() -> None:
    """Export the test secret env vars so child imports see them."""
    os.environ["__TEST_JWT_MASTER_KEY"] = JWT_MASTER_KEY
    os.environ["__TEST_FIELD_ENCRYPTION_MASTER_KEY"] = FIELD_ENCRYPTION_MASTER_KEY
    os.environ["__TEST_INTER_SERVICE_HMAC_SECRET"] = INTER_SERVICE_HMAC_SECRET
    os.environ["JWT_MASTER_KEY"] = JWT_MASTER_KEY
    os.environ["FIELD_ENCRYPTION_MASTER_KEY"] = FIELD_ENCRYPTION_MASTER_KEY
    os.environ["INTER_SERVICE_HMAC_SECRET"] = INTER_SERVICE_HMAC_SECRET
