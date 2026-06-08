"""Routing table tests — must longest-prefix-match correctly."""

from __future__ import annotations

from api_gateway.routing import match


def test_login_routes_to_auth_service_public() -> None:
    rule = match("/api/v1/auth/login")
    assert rule is not None
    assert "auth-service" in rule.backend_url
    assert rule.requires_auth is False


def test_logout_routes_to_auth_service_authenticated() -> None:
    rule = match("/api/v1/auth/logout")
    assert rule is not None
    assert rule.requires_auth is True


def test_users_routes_to_iam_authenticated() -> None:
    rule = match("/api/v1/users/me")
    assert rule is not None
    assert "iam-service" in rule.backend_url
    assert rule.requires_auth is True


def test_orgs_id_routes_to_iam_authenticated() -> None:
    rule = match("/api/v1/orgs/00000000-0000-0000-0000-000000000000/members")
    assert rule is not None
    assert "iam-service" in rule.backend_url


def test_unknown_path_returns_none() -> None:
    assert match("/api/v2/widgets") is None
    assert match("/something-else") is None


def test_longest_prefix_wins_logout_over_login_prefix() -> None:
    # /api/v1/auth/logout should win over /api/v1/auth/login even though both
    # have the same base — verify by length tie-breaking semantics.
    rule = match("/api/v1/auth/logout-all")
    assert rule is not None
    assert rule.requires_auth is True
