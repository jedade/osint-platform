"""Unit tests for the IAM client (HMAC-signed call to iam-service).

The signer adds X-Service-Name / X-Timestamp / X-Nonce / X-Signature headers
which iam-service would validate on its side. Here we just verify the client's
contract: outbound headers present, parsing OK on success, fail-open on error.
"""

from __future__ import annotations

import secrets
from uuid import uuid4

import httpx
import pytest

from osint_common.hmac import HMACSigner

from auth_service.clients.iam_client import IAMClient, IAMResolvedContext, IAMResolvedOrg


def _make_client(transport: httpx.MockTransport, *, fail_open: bool = True) -> IAMClient:
    signer = HMACSigner(service_name="auth-service", secret=secrets.token_bytes(32))
    client = IAMClient(base_url="http://iam-service:8000", signer=signer, fail_open=fail_open)
    # Inject our transport-mock by monkey-patching httpx.AsyncClient briefly
    # via the test fixture below.
    return client


@pytest.mark.asyncio
async def test_resolve_context_happy_path(monkeypatch) -> None:
    user_id = uuid4()
    org_id = uuid4()
    captured: dict = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = request.content
        return httpx.Response(
            200,
            json={
                "user_id": str(user_id),
                "email": "alice@example.com",
                "full_name": "Alice",
                "is_platform_admin": False,
                "status": "active",
                "active_org": {
                    "organization_id": str(org_id),
                    "role_slug": "owner",
                    "permissions": ["users:read", "org:update"],
                },
                "available_orgs": [str(org_id)],
            },
        )

    transport = httpx.MockTransport(handler)

    def _make(*args, **kwargs):  # noqa: ANN001, ANN002, ANN003
        kwargs["transport"] = transport
        return httpx.AsyncClient(*args, **kwargs)

    monkeypatch.setattr("auth_service.clients.iam_client.httpx.AsyncClient", _make)

    client = _make_client(transport)
    ctx = await client.resolve_context(user_id=user_id)

    assert ctx.user_id == user_id
    assert ctx.email == "alice@example.com"
    assert ctx.active_org is not None
    assert ctx.active_org.role_slug == "owner"
    assert ctx.active_org.permissions == ["users:read", "org:update"]

    # HMAC headers were sent
    h = captured["headers"]
    assert "x-service-name" in h
    assert "x-timestamp" in h
    assert "x-nonce" in h
    assert "x-signature" in h
    assert h["x-service-name"] == "auth-service"


@pytest.mark.asyncio
async def test_fail_open_returns_empty_on_http_error(monkeypatch) -> None:
    user_id = uuid4()

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    transport = httpx.MockTransport(handler)

    def _make(*args, **kwargs):  # noqa: ANN001, ANN002, ANN003
        kwargs["transport"] = transport
        return httpx.AsyncClient(*args, **kwargs)

    monkeypatch.setattr("auth_service.clients.iam_client.httpx.AsyncClient", _make)

    client = _make_client(transport, fail_open=True)
    ctx = await client.resolve_context(user_id=user_id)
    assert ctx.user_id == user_id
    assert ctx.active_org is None
    assert ctx.is_platform_admin is False


@pytest.mark.asyncio
async def test_fail_closed_raises(monkeypatch) -> None:
    user_id = uuid4()

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    transport = httpx.MockTransport(handler)

    def _make(*args, **kwargs):  # noqa: ANN001, ANN002, ANN003
        kwargs["transport"] = transport
        return httpx.AsyncClient(*args, **kwargs)

    monkeypatch.setattr("auth_service.clients.iam_client.httpx.AsyncClient", _make)

    client = _make_client(transport, fail_open=False)
    with pytest.raises(httpx.HTTPError):
        await client.resolve_context(user_id=user_id)


def test_empty_context_factory() -> None:
    uid = uuid4()
    ctx = IAMResolvedContext.empty(user_id=uid, email="x@y.com")
    assert ctx.user_id == uid
    assert ctx.active_org is None
    assert ctx.is_platform_admin is False
    assert ctx.available_orgs == []


def test_resolved_org_strict_extra_forbid() -> None:
    """API3: must reject unknown fields in the IAM response."""
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        IAMResolvedOrg(
            organization_id=uuid4(),
            role_slug="owner",
            permissions=[],
            secret_admin_flag=True,  # type: ignore[call-arg]
        )
