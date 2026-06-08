"""Trust-header construction + inbound stripping rules.

API3 / privilege-escalation guard: a client MUST NOT be able to pre-set any
X-* header (e.g. X-Platform-Admin: true). The proxy strips ALL inbound X-*
headers before forwarding and injects only the validated ones.
"""

from __future__ import annotations

from api_gateway.auth_context import headers_from_claims
from api_gateway.proxy import _is_forbidden_inbound  # noqa: PLC2701


def test_x_headers_are_stripped() -> None:
    assert _is_forbidden_inbound("X-User-Id")
    assert _is_forbidden_inbound("x-platform-admin")
    assert _is_forbidden_inbound("X-Permissions")


def test_authorization_is_stripped_after_gateway_reads_it() -> None:
    assert _is_forbidden_inbound("Authorization")


def test_hop_by_hop_headers_are_stripped() -> None:
    for h in ("connection", "transfer-encoding", "te", "host", "upgrade"):
        assert _is_forbidden_inbound(h)


def test_normal_headers_pass_through() -> None:
    assert not _is_forbidden_inbound("Content-Type")
    assert not _is_forbidden_inbound("Accept")
    assert not _is_forbidden_inbound("User-Agent")


def test_headers_from_claims_includes_all_trust_fields() -> None:
    claims = {
        "sub": "00000000-0000-0000-0000-000000000001",
        "email": "alice@example.com",
        "is_platform_admin": True,
        "active_org_id": "00000000-0000-0000-0000-000000000002",
        "org_role": "admin",
        "permissions": ["users:read", "audit:read"],
        "aal": "AAL2",
        "session_id": "00000000-0000-0000-0000-000000000003",
        "jti": "00000000-0000-0000-0000-000000000004",
    }
    headers = headers_from_claims(claims)
    assert headers["X-User-Id"] == claims["sub"]
    assert headers["X-User-Email"] == claims["email"]
    assert headers["X-Platform-Admin"] == "true"
    assert headers["X-Active-Org-Id"] == claims["active_org_id"]
    assert headers["X-Org-Role"] == "admin"
    assert headers["X-Permissions"] == "users:read,audit:read"
    assert headers["X-AAL"] == "AAL2"
    assert headers["X-Session-Id"] == claims["session_id"]
    assert headers["X-Jti"] == claims["jti"]


def test_headers_omit_org_when_absent() -> None:
    claims = {
        "sub": "00000000-0000-0000-0000-000000000001",
        "email": "alice@example.com",
        "is_platform_admin": False,
        "active_org_id": None,
        "org_role": None,
        "permissions": [],
        "aal": "AAL1",
        "session_id": "00000000-0000-0000-0000-000000000003",
        "jti": "00000000-0000-0000-0000-000000000004",
    }
    headers = headers_from_claims(claims)
    assert "X-Active-Org-Id" not in headers
    assert "X-Org-Role" not in headers
    assert headers["X-Permissions"] == ""


def test_headers_ignore_non_string_perms() -> None:
    claims = {
        "sub": "00000000-0000-0000-0000-000000000001",
        "email": "x@y.com",
        "is_platform_admin": False,
        "active_org_id": None,
        "org_role": None,
        "permissions": ["users:read", 42, None, "audit:read"],  # malformed entries
        "aal": "AAL1",
        "session_id": "00000000-0000-0000-0000-000000000003",
        "jti": "00000000-0000-0000-0000-000000000004",
    }
    headers = headers_from_claims(claims)
    assert headers["X-Permissions"] == "users:read,audit:read"
