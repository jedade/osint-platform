"""Invitation flow: send, accept, revoke.

Tokens are URL-safe random (256 bits), stored as SHA-256 hashes; the plaintext
is returned ONCE so the API/email layer can deliver the link.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from iam_service.config import Settings
from iam_service.db.models import Invitation
from iam_service.domain.audit_service import AuditService
from iam_service.repositories.invitations import InvitationRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.roles import RoleRepository
from osint_common.crypto import random_token, sha256_hex
from osint_common.errors import (
    AuthenticationError,
    BusinessRuleError,
    NotFoundError,
)


@dataclass(slots=True)
class IssuedInvitation:
    invitation_id: UUID
    token: str  # raw token — return ONCE


@dataclass(slots=True)
class InvitationService:
    settings: Settings
    invitations: InvitationRepository
    memberships: MembershipRepository
    roles: RoleRepository
    audit: AuditService

    async def invite(
        self,
        *,
        organization_id: UUID,
        email: str,
        role_id: UUID,
        actor_user_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> IssuedInvitation:
        # Role must be valid for this org
        role = await self.roles.get(role_id)
        if role is None or (
            role.organization_id is not None and role.organization_id != organization_id
        ):
            raise NotFoundError("role")

        # Don't re-invite an existing pending invitation (refresh instead).
        existing = await self.invitations.list_for_org(organization_id, status="pending")
        if any(inv.email == email for inv in existing):
            raise BusinessRuleError("a pending invitation for this email already exists")

        token = random_token(32)
        invitation = await self.invitations.create(
            organization_id=organization_id,
            email=email.lower().strip(),
            role_id=role_id,
            invited_by=actor_user_id,
            token_hash=sha256_hex(token),
            ttl_hours=self.settings.INVITATION_TTL_HOURS,
        )
        await self.audit.record(
            action="invitation.sent",
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            target_type="invitation",
            target_id=str(invitation.id),
            metadata={"to_email_domain": email.split("@", 1)[1] if "@" in email else None},
            ip=ip,
            user_agent=user_agent,
        )
        return IssuedInvitation(invitation_id=invitation.id, token=token)

    async def accept(
        self,
        *,
        token: str,
        accepting_user_id: UUID,
        accepting_user_email: str,
        ip: str | None,
        user_agent: str | None,
    ) -> Invitation:
        invitation = await self.invitations.get_pending_by_token(sha256_hex(token))
        if invitation is None:
            raise AuthenticationError("invalid or used invitation")
        if invitation.expires_at < datetime.now(UTC):
            raise AuthenticationError("invitation expired")
        if invitation.email.lower() != accepting_user_email.lower():
            # Anti-redirect: only the invited email can accept.
            raise AuthenticationError("invitation is for a different email")

        existing = await self.memberships.get(invitation.organization_id, accepting_user_id)
        if existing is not None:
            await self.invitations.mark_accepted(invitation.id)
            return invitation

        await self.memberships.create(
            organization_id=invitation.organization_id,
            user_id=accepting_user_id,
            role_id=invitation.role_id,
        )
        await self.invitations.mark_accepted(invitation.id)
        await self.audit.record(
            action="invitation.accepted",
            organization_id=invitation.organization_id,
            actor_user_id=accepting_user_id,
            target_type="invitation",
            target_id=str(invitation.id),
            metadata={"role_id": str(invitation.role_id)},
            ip=ip,
            user_agent=user_agent,
        )
        return invitation

    async def revoke(
        self,
        *,
        invitation_id: UUID,
        actor_user_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        inv = await self.invitations.get(invitation_id)
        if inv is None or inv.status != "pending":
            raise NotFoundError("invitation")
        await self.invitations.mark_revoked(invitation_id)
        await self.audit.record(
            action="invitation.revoked",
            organization_id=inv.organization_id,
            actor_user_id=actor_user_id,
            target_type="invitation",
            target_id=str(invitation_id),
            metadata={},
            ip=ip,
            user_agent=user_agent,
        )
