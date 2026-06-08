"""HMAC-SHA-256 inter-service authentication.

Pattern: every internal-to-internal HTTP call is signed with a shared secret
(rotated regularly via secrets manager). Receivers verify signature, timestamp
window, and nonce replay before processing the request.

Headers (all required):
    X-Service-Name      sender service slug (allowlist-checked)
    X-Request-ID        UUID propagated across the call chain
    X-Timestamp         unix seconds (±30s window)
    X-Nonce             16 random bytes hex (replay protection, Redis 60s TTL)
    X-Signature         hex HMAC-SHA-256 over the canonical string

Canonical string format:
    METHOD + "\\n" + PATH + "\\n" + TIMESTAMP + "\\n" + NONCE + "\\n" + sha256_hex(body)
"""

from osint_common.hmac.signer import HMACSigner, canonical_string
from osint_common.hmac.verifier import HMACVerifier, InvalidHMACError

__all__ = [
    "HMACSigner",
    "HMACVerifier",
    "InvalidHMACError",
    "canonical_string",
]
