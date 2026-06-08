"""Security: every route in the gateway table must be EXPLICITLY classified.

Defends against a silent regression where someone adds a new prefix and
forgets to mark it `requires_auth=True`.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (_ROOT / "libs" / "osint-common", _ROOT / "services" / "api-gateway"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pytest

from api_gateway.routing import ROUTES, match

pytestmark = pytest.mark.security


# The only routes that legitimately don't require auth. Adding to this list is
# a deliberate security review item.
PUBLIC_PREFIXES = frozenset(
    {
        "/api/v1/auth/register",
        "/api/v1/auth/verify-email",
        "/api/v1/auth/login",
        "/api/v1/auth/mfa/verify",
        "/api/v1/auth/refresh",
        "/api/v1/auth/oauth/",
        "/api/v1/auth/password/reset/request",
        "/api/v1/auth/password/reset/confirm",
    }
)


def test_routing_table_explicit_auth_classification() -> None:
    """Every public route must appear in the allowlist above; everything else MUST be authenticated."""
    for rule in ROUTES:
        if rule.requires_auth is False:
            assert rule.prefix in PUBLIC_PREFIXES, (
                f"Route {rule.prefix} is marked public but is not in the security review allowlist."
            )


def test_users_orgs_invitations_require_auth() -> None:
    """Sanity: any path touching IAM data must be behind a JWT."""
    for path in (
        "/api/v1/users/me",
        "/api/v1/orgs",
        "/api/v1/orgs/00000000-0000-0000-0000-000000000000/members",
        "/api/v1/invitations/accept",
        "/api/v1/permissions",
    ):
        rule = match(path)
        assert rule is not None
        assert rule.requires_auth is True, f"{path} unexpectedly classified as public"
