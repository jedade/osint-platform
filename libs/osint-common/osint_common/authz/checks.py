"""Pure authorization checks. Raise DomainError subclasses on failure.

Framework-agnostic: services compose these inside FastAPI dependencies.
"""

from __future__ import annotations

from uuid import UUID

from osint_common.auth.context import AAL, AuthContext
from osint_common.errors import (
    NotFoundError,
    PermissionDeniedError,
    PolicySignatureRequiredError,
    ReauthRequiredError,
)


def assert_permission(ctx: AuthContext, permission: str) -> None:
    """API5 (BFLA) check. Platform admins bypass per-permission checks."""
    if not ctx.has_permission(permission):
        raise PermissionDeniedError("missing permission")


def assert_org_member(ctx: AuthContext, org_id: UUID) -> None:
    """API1 (BOLA) gate: raise NotFound to avoid revealing org existence."""
    if ctx.active_org_id != org_id and not ctx.is_platform_admin:
        # Intentional 404, NOT 403, to prevent existence-enumeration.
        raise NotFoundError("organization")


def assert_aal_sufficient(ctx: AuthContext, required: AAL) -> None:
    """Action requires at least `required` AAL (NIST 800-63B-4)."""
    order = {AAL.AAL1: 1, AAL.AAL2: 2, AAL.AAL3: 3}
    if order[ctx.aal] < order[required]:
        raise PermissionDeniedError(
            "insufficient authentication assurance level",
            details={"required_aal": required.value, "current_aal": ctx.aal.value},
        )


def assert_recent_full_auth(ctx: AuthContext, max_age_hours: int = 12) -> None:
    """NIST §7.2: force re-auth for sensitive actions if session is older than 12h."""
    if ctx.requires_reauth_for(max_age_hours):
        raise ReauthRequiredError(
            "re-authentication required for this action",
            details={"max_age_hours": max_age_hours},
        )


def assert_policy_signed(
    *,
    signed: bool,
    needs_resign: bool,
    current_version: str | None = None,
    signed_version: str | None = None,
) -> None:
    """Org-level gate: the acceptable-use policy must be signed and up-to-date.

    Pure function — services compose it inside a FastAPI dependency that has
    already fetched the policy state for the active org (via IAM repo or an
    internal /policy/status call, with a short Redis cache to avoid hammering).
    Both never-signed and stale-signature paths raise the same error type but
    with distinct `code` and `details`, so the SPA can show the right copy.
    """
    if not signed:
        raise PolicySignatureRequiredError(
            needs_resign=False,
            current_version=current_version,
            signed_version=signed_version,
        )
    if needs_resign:
        raise PolicySignatureRequiredError(
            needs_resign=True,
            current_version=current_version,
            signed_version=signed_version,
        )
