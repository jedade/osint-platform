"""Security: the gateway MUST strip every client-supplied X-* header.

Without this guard, a client could send `X-Platform-Admin: true` and the
backend's `auth_context` dependency would happily trust it.

This is a unit-level guard test (no testcontainers needed); the proxy logic
is pure-Python.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "libs" / "osint-common", _ROOT / "services" / "api-gateway"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

from api_gateway.proxy import _is_forbidden_inbound  # noqa: PLC2701

pytestmark = pytest.mark.security


@pytest.mark.parametrize(
    "header",
    [
        "X-Platform-Admin",
        "X-User-Id",
        "X-User-Email",
        "X-Permissions",
        "X-Active-Org-Id",
        "X-Org-Role",
        "X-AAL",
        "X-Session-Id",
        "X-Jti",
        "x-platform-admin",  # case-insensitive
        "X-Forwarded-For",   # ALSO stripped — gateway sets its own from request.client
    ],
)
def test_every_x_header_is_forbidden_inbound(header: str) -> None:
    assert _is_forbidden_inbound(header)


def test_authorization_is_forbidden_inbound() -> None:
    """Gateway reads Authorization once then strips it before forwarding."""
    assert _is_forbidden_inbound("Authorization")
    assert _is_forbidden_inbound("authorization")


@pytest.mark.parametrize(
    "header",
    ["connection", "keep-alive", "te", "trailers", "transfer-encoding", "upgrade", "host"],
)
def test_hop_by_hop_headers_are_forbidden(header: str) -> None:
    assert _is_forbidden_inbound(header)


@pytest.mark.parametrize(
    "header",
    ["Content-Type", "Accept", "User-Agent", "Accept-Language", "Cookie"],
)
def test_normal_headers_pass_through(header: str) -> None:
    assert not _is_forbidden_inbound(header)
