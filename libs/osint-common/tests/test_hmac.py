"""Tests for HMAC inter-service signer/verifier."""

from __future__ import annotations

import secrets

import pytest

from osint_common.hmac import HMACSigner, HMACVerifier, InvalidHMACError


class _InMemoryNonceStore:
    def __init__(self) -> None:
        self._used: set[str] = set()

    async def reserve(self, nonce: str, ttl_seconds: int) -> bool:
        if nonce in self._used:
            return False
        self._used.add(nonce)
        return True


@pytest.mark.asyncio
async def test_signer_verifier_roundtrip() -> None:
    secret = secrets.token_bytes(32)
    signer = HMACSigner(service_name="api-gateway", secret=secret)
    verifier = HMACVerifier(
        secret=secret,
        allowed_services=frozenset({"api-gateway"}),
        nonce_store=_InMemoryNonceStore(),
    )
    headers = signer.sign("POST", "/api/v1/internal/verify", b'{"token":"x"}')
    await verifier.verify(
        method="POST",
        path="/api/v1/internal/verify",
        body=b'{"token":"x"}',
        service_name=headers.service_name,
        timestamp=str(headers.timestamp),
        nonce=headers.nonce,
        signature=headers.signature,
    )


@pytest.mark.asyncio
async def test_rejects_bad_signature() -> None:
    secret = secrets.token_bytes(32)
    signer = HMACSigner(service_name="api-gateway", secret=secret)
    verifier = HMACVerifier(
        secret=secrets.token_bytes(32),  # DIFFERENT secret
        allowed_services=frozenset({"api-gateway"}),
        nonce_store=_InMemoryNonceStore(),
    )
    headers = signer.sign("GET", "/x", b"")
    with pytest.raises(InvalidHMACError):
        await verifier.verify(
            method="GET",
            path="/x",
            body=b"",
            service_name=headers.service_name,
            timestamp=str(headers.timestamp),
            nonce=headers.nonce,
            signature=headers.signature,
        )


@pytest.mark.asyncio
async def test_rejects_replay() -> None:
    secret = secrets.token_bytes(32)
    signer = HMACSigner(service_name="api-gateway", secret=secret)
    store = _InMemoryNonceStore()
    verifier = HMACVerifier(
        secret=secret,
        allowed_services=frozenset({"api-gateway"}),
        nonce_store=store,
    )
    headers = signer.sign("GET", "/x", b"")
    await verifier.verify(
        method="GET",
        path="/x",
        body=b"",
        service_name=headers.service_name,
        timestamp=str(headers.timestamp),
        nonce=headers.nonce,
        signature=headers.signature,
    )
    with pytest.raises(InvalidHMACError, match="replayed"):
        await verifier.verify(
            method="GET",
            path="/x",
            body=b"",
            service_name=headers.service_name,
            timestamp=str(headers.timestamp),
            nonce=headers.nonce,
            signature=headers.signature,
        )


@pytest.mark.asyncio
async def test_rejects_unknown_service() -> None:
    secret = secrets.token_bytes(32)
    signer = HMACSigner(service_name="evil-service", secret=secret)
    verifier = HMACVerifier(
        secret=secret,
        allowed_services=frozenset({"api-gateway", "auth-service"}),
        nonce_store=_InMemoryNonceStore(),
    )
    headers = signer.sign("GET", "/x", b"")
    with pytest.raises(InvalidHMACError, match="service"):
        await verifier.verify(
            method="GET",
            path="/x",
            body=b"",
            service_name=headers.service_name,
            timestamp=str(headers.timestamp),
            nonce=headers.nonce,
            signature=headers.signature,
        )
