"""Authorization helpers shared by all services.

What lives here:
- `require_permission(perm)` decorator/dependency for FastAPI routes (API5).
- `verify_org_resource_ownership` to prevent BOLA (API1).
- `assert_aal_sufficient` for actions that require AAL2/AAL3.
- `assert_recent_full_auth` for re-auth-on-critical-action (NIST §7.2).

Implementations are framework-agnostic; FastAPI shims live in each service.
"""

from osint_common.authz.checks import (
    assert_aal_sufficient,
    assert_org_member,
    assert_permission,
    assert_policy_signed,
    assert_recent_full_auth,
)

__all__ = [
    "assert_aal_sufficient",
    "assert_org_member",
    "assert_permission",
    "assert_policy_signed",
    "assert_recent_full_auth",
]
