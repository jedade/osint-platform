"""HMAC signer for outbound inter-service requests."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from uuid import UUID, uuid4


def canonical_string(
    method: str,
    path: str,
    timestamp: int,
    nonce: str,
    body: bytes,
) -> bytes:
    """Build the byte string that gets HMAC'd. Order and separators MUST match the verifier."""
    body_hash = hashlib.sha256(body).hexdigest()
    return f"{method.upper()}\n{path}\n{timestamp}\n{nonce}\n{body_hash}".encode()


@dataclass(frozen=True, slots=True)
class SignedHeaders:
    """Headers to attach to the outbound request."""

    service_name: str
    request_id: UUID
    timestamp: int
    nonce: str
    signature: str

    def to_dict(self) -> dict[str, str]:
        return {
            "X-Service-Name": self.service_name,
            "X-Request-ID": str(self.request_id),
            "X-Timestamp": str(self.timestamp),
            "X-Nonce": self.nonce,
            "X-Signature": self.signature,
        }


@dataclass(frozen=True, slots=True)
class HMACSigner:
    """Sign outbound internal requests."""

    service_name: str
    secret: bytes

    def sign(
        self,
        method: str,
        path: str,
        body: bytes = b"",
        *,
        request_id: UUID | None = None,
        timestamp: int | None = None,
    ) -> SignedHeaders:
        ts = timestamp if timestamp is not None else int(time.time())
        nonce = secrets.token_hex(16)
        msg = canonical_string(method, path, ts, nonce, body)
        sig = hmac.new(self.secret, msg, hashlib.sha256).hexdigest()
        return SignedHeaders(
            service_name=self.service_name,
            request_id=request_id or uuid4(),
            timestamp=ts,
            nonce=nonce,
            signature=sig,
        )
