"""Auth context: the validated identity carried through a request.

Built from a JWT after full validation (signature + claims). All downstream
authorization checks read from this object — they never re-decode the JWT.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AAL(StrEnum):
    """Authentication Assurance Level — NIST SP 800-63B-4."""

    AAL1 = "AAL1"  # single factor (password only)
    AAL2 = "AAL2"  # two factors (password + email OOB / TOTP / etc.)
    AAL3 = "AAL3"  # hardware authenticator (WebAuthn / FIDO2) — Phase 2


class JWTClaims(BaseModel):
    """Strict, validated JWT claims (ASVS V9 — self-contained tokens).

    Always parsed via this model — never pass raw dicts around. `extra='forbid'`
    rejects unknown claims to prevent claim-injection attacks.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    # Registered claims (RFC 7519)
    iss: str
    sub: UUID                                # user_id
    aud: str
    exp: int
    iat: int
    nbf: int
    jti: UUID                                # unique JWT id (for revocation)
    kid: str                                 # key id (JWKS lookup)

    # Custom claims
    email: str
    email_verified: bool
    is_platform_admin: bool = False
    active_org_id: UUID | None = None
    org_role: str | None = None              # role slug, e.g. "owner", "admin"
    permissions: list[str] = Field(default_factory=list)
    aal: AAL = AAL.AAL1
    amr: list[str] = Field(default_factory=list)  # auth methods used (pwd, otp, oauth)
    session_id: UUID


class AuthContext(BaseModel):
    """The identity propagated through every request.

    Created by the api-gateway after JWT validation, attached to `request.state`,
    and consumed by route handlers via dependency injection.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: UUID
    email: str
    email_verified: bool
    is_platform_admin: bool
    active_org_id: UUID | None
    org_role: str | None
    permissions: frozenset[str]
    aal: AAL
    session_id: UUID
    jti: UUID
    issued_at: datetime
    expires_at: datetime
    last_full_auth_at: datetime | None = None  # populated from session, used for re-auth checks

    @classmethod
    def from_claims(cls, claims: JWTClaims) -> Self:
        return cls(
            user_id=claims.sub,
            email=claims.email,
            email_verified=claims.email_verified,
            is_platform_admin=claims.is_platform_admin,
            active_org_id=claims.active_org_id,
            org_role=claims.org_role,
            permissions=frozenset(claims.permissions),
            aal=claims.aal,
            session_id=claims.session_id,
            jti=claims.jti,
            issued_at=datetime.fromtimestamp(claims.iat),
            expires_at=datetime.fromtimestamp(claims.exp),
        )

    def has_permission(self, permission: str) -> bool:
        """Check a single permission (exact match)."""
        return permission in self.permissions or self.is_platform_admin

    def has_any_permission(self, *perms: str) -> bool:
        return self.is_platform_admin or any(p in self.permissions for p in perms)

    def has_all_permissions(self, *perms: str) -> bool:
        return self.is_platform_admin or all(p in self.permissions for p in perms)

    def is_org_member(self, org_id: UUID) -> bool:
        return self.active_org_id == org_id or self.is_platform_admin

    def requires_reauth_for(self, max_age_hours: int = 12) -> bool:
        """NIST §7.2: AAL2 sessions require re-auth every 12h for sensitive ops."""
        if self.last_full_auth_at is None:
            return True
        age_seconds = (datetime.now(self.last_full_auth_at.tzinfo) - self.last_full_auth_at).total_seconds()
        return age_seconds > max_age_hours * 3600
