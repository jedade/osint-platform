"""Policy adherence signing.

Two modes (frontend choice):
- `code` — OTP delivered by email, then verified via /policy/sign/confirm
- `signature` — user types the org name in the SPA and signs immediately
  (still goes through this service so the audit entry + DB state are
  consistent; we treat it as an in-line confirmation)

Audit: every successful signing produces a severity='critical' entry with the
org name, policy version, locale, signer, IP and user-agent. The audit log is
hash-chained + Postgres-RULE'd append-only, so the signature record is
tamper-evident.

Compliance:
- Bénin — Loi 2017-20 (Code du numérique) Art. 269+ : signature électronique
  simple valide via OTP par email (preuve de contrôle de l'adresse).
- UE — eIDAS 910/2014 : équivalent.
- RGPD Art. 7 : consentement libre, spécifique, éclairé, univoque.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

import hashlib
import hmac

from osint_common.crypto import constant_time_compare
from osint_common.errors import (
    AuthenticationError,
    BusinessRuleError,
    NotFoundError,
    ValidationError,
)

from iam_service.config import Settings
from iam_service.db.models import Organization
from iam_service.domain.audit_service import AuditService
from iam_service.domain.policy_versions import (
    CURRENT_POLICY_VERSION,
    normalize_locale,
)
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.policy_signing import PolicySigningRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository

# SHA-256 + constant-time compare for the OTP. Same rationale as the auth
# MFA code: 10^6 entropy + ≤ 5 attempts + 10-min TTL — a slow KDF buys
# nothing here, and pinning bcrypt 4.x to placate passlib 1.7's broken
# self-test added more friction than security.
def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _verify_code(code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(_hash_code(code), stored_hash)


_DUMMY_HASH = _hash_code("000000")  # for timing-flat "not found" branch


def _gen_code(digits: int = 6) -> str:
    return f"{secrets.randbelow(10 ** digits):0{digits}d}"


@dataclass(slots=True)
class PolicyOTPIssued:
    challenge_id: UUID
    expires_at: datetime
    code: str  # plaintext — used by the email sender, NEVER stored, NEVER returned to client


@dataclass(slots=True)
class PolicySigningService:
    settings: Settings
    organizations: OrganizationRepository
    memberships: MembershipRepository
    roles: RoleRepository
    users: UserRepository
    challenges: PolicySigningRepository
    audit: AuditService

    async def _assert_can_sign(self, *, organization_id: UUID, user_id: UUID) -> Organization:
        """Caller must be an OWNER of the org (only owners can bind the company)."""
        org = await self.organizations.get(organization_id)
        if org is None or org.deleted_at is not None:
            raise NotFoundError("organization")

        membership = await self.memberships.get(organization_id, user_id)
        if membership is None:
            raise NotFoundError("organization")
        owner_role = await self.roles.get_system_by_slug("owner")
        if owner_role is None or membership.role_id != owner_role.id:
            raise BusinessRuleError("only owners may sign the security charter")
        return org

    async def request_otp(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        locale: str,
        ip: str | None,
        user_agent: str | None,
    ) -> tuple[PolicyOTPIssued, str, Organization]:
        """Issue an OTP. Returns (issued, user_email, org) — caller sends the email."""
        org = await self._assert_can_sign(organization_id=organization_id, user_id=user_id)
        if org.policy_signed_at is not None and org.policy_version == CURRENT_POLICY_VERSION:
            raise BusinessRuleError("policy already signed for this version")

        user = await self.users.get(user_id)
        if user is None:
            raise NotFoundError("user")

        await self.challenges.invalidate_pending(organization_id=organization_id, user_id=user_id)

        code = _gen_code(6)
        code_hash = _hash_code(code)
        loc = normalize_locale(locale)
        challenge = await self.challenges.create(
            organization_id=organization_id,
            user_id=user_id,
            code_hash=code_hash,
            policy_version=CURRENT_POLICY_VERSION,
            policy_locale=loc,
            ttl_seconds=self.settings.POLICY_OTP_TTL_SECONDS,
            ip=ip,
            user_agent=user_agent,
        )
        return (
            PolicyOTPIssued(
                challenge_id=challenge.id,
                expires_at=challenge.expires_at,
                code=code,
            ),
            user.email,
            org,
        )

    async def confirm_otp(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        code: str,
        ip: str | None,
        user_agent: str | None,
    ) -> Organization:
        org = await self._assert_can_sign(organization_id=organization_id, user_id=user_id)

        challenge = await self.challenges.latest_pending(
            organization_id=organization_id, user_id=user_id
        )
        if challenge is None:
            _verify_code("000000", _DUMMY_HASH)  # timing-stable
            raise AuthenticationError("invalid or expired code")

        if challenge.expires_at < datetime.now(timezone.utc):
            raise AuthenticationError("code expired")
        if challenge.attempts >= challenge.max_attempts:
            await self.challenges.consume(challenge.id)
            raise AuthenticationError("too many attempts; request a new code")
        if challenge.policy_version != CURRENT_POLICY_VERSION:
            await self.challenges.consume(challenge.id)
            raise ValidationError("policy version changed during signing; restart")

        if not _verify_code(code, challenge.code_hash):
            new_attempts = await self.challenges.increment_attempts(challenge.id)
            if new_attempts >= challenge.max_attempts:
                await self.challenges.consume(challenge.id)
            raise AuthenticationError("invalid code")

        await self.challenges.consume(challenge.id)
        return await self._record_signature(
            org=org,
            user_id=user_id,
            policy_locale=challenge.policy_locale,
            via="code",
            ip=ip,
            user_agent=user_agent,
        )

    async def sign_inline(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        typed_org_name: str,
        locale: str,
        ip: str | None,
        user_agent: str | None,
    ) -> Organization:
        """In-line signature: user types the org's display name verbatim.

        We compare timing-safely against the stored name. This is a UX-friendlier
        path than OTP for users already authenticated; the legal weight is the
        same provided the user is authenticated AAL2 (re-auth recently).
        """
        org = await self._assert_can_sign(organization_id=organization_id, user_id=user_id)
        if not constant_time_compare(typed_org_name.strip().lower(), org.name.strip().lower()):
            raise ValidationError("typed organization name does not match")
        return await self._record_signature(
            org=org,
            user_id=user_id,
            policy_locale=normalize_locale(locale),
            via="signature",
            ip=ip,
            user_agent=user_agent,
        )

    async def _record_signature(
        self,
        *,
        org: Organization,
        user_id: UUID,
        policy_locale: str,
        via: Literal["code", "signature"],
        ip: str | None,
        user_agent: str | None,
    ) -> Organization:
        now = datetime.now(timezone.utc)
        org.policy_signed_at = now
        org.policy_version = CURRENT_POLICY_VERSION
        org.policy_locale = policy_locale
        org.policy_signed_by_user_id = user_id
        org.policy_signed_via = via

        await self.audit.record(
            action="organization.policy_signed",
            organization_id=org.id,
            actor_user_id=user_id,
            target_type="organization",
            target_id=str(org.id),
            metadata={
                "policy_version": CURRENT_POLICY_VERSION,
                "policy_locale": policy_locale,
                "via": via,
                "legal_basis": [
                    "GDPR Art. 7 (consent)",
                    "eIDAS 910/2014 (electronic signature)",
                    "Benin Digital Code Art. 269+ (signature électronique simple)",
                ],
            },
            ip=ip,
            user_agent=user_agent,
            severity="critical",
        )
        return org
