"""Handles `user.registered` events from auth-service.

For each event, in ONE transaction:
1. Idempotency check: skip if event_id is already in `processed_events`.
2. Create the user row.
3. Create the organization (custom name OR personal).
4. Create the owner role for the org (system roles are global, but the
   membership references the OWNER system role directly).
5. Insert membership.
6. Audit log entry.
7. Mark event as processed.

If anything fails, the whole transaction rolls back and the consumer will
retry the event (the publisher uses at-least-once delivery).
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import structlog

from iam_service.config import Settings
from iam_service.domain.audit_service import AuditService
from iam_service.domain.slugger import make_slug, with_suffix
from iam_service.repositories.invitations import InvitationRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.processed_events import ProcessedEventRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class UserProvisioningService:
    settings: Settings
    users: UserRepository
    orgs: OrganizationRepository
    roles: RoleRepository
    memberships: MembershipRepository
    processed: ProcessedEventRepository
    audit: AuditService
    invitations: InvitationRepository | None = None  # optional for tests

    async def handle_user_registered(
        self,
        *,
        event_id: UUID,
        user_id: UUID,
        email: str,
        full_name: str,
        organization_name: str | None,
    ) -> None:
        if not await self.processed.mark_if_new(event_id=event_id, event_type="user.registered"):
            logger.info("event_already_processed", event_id=str(event_id))
            return

        existing = await self.users.get(user_id)
        if existing is not None:
            logger.warning("user_already_exists", user_id=str(user_id))
            return

        # 1. user row
        await self.users.create(user_id=user_id, email=email, full_name=full_name)

        # 2. organization — but ONLY if the user isn't being onboarded via an
        # invitation. Inviting someone shouldn't leave them with a stray
        # personal org cluttering their dashboard. They'll get their
        # membership through the invitation-accept flow.
        if self.invitations is not None and not organization_name:
            pending = await self.invitations.list_pending_for_email(email)
            if pending:
                logger.info(
                    "user_registered_with_pending_invite_skip_personal_org",
                    user_id=str(user_id),
                    pending_count=len(pending),
                )
                # User row created; org+membership intentionally skipped.
                # Note: also skip the "organization.created" audit entry since
                # we didn't create one. We still record the user creation.
                await self.audit.record(
                    action="user.registered",
                    # No org_id — the user has no membership yet. Stays
                    # NULL on the audit row.
                    organization_id=None,
                    actor_user_id=user_id,
                    actor_type="system",
                    target_type="user",
                    target_id=str(user_id),
                    metadata={
                        "email": _mask_email(email),
                        "via": "auth-service.event",
                        "awaiting_invitation_acceptance": True,
                    },
                )
                return

        org_name = organization_name or (
            f"{full_name.split(maxsplit=1)[0]}'s workspace" if full_name else "Workspace"
        )
        org_type = "company" if organization_name else "personal"
        slug = make_slug(org_name)
        # Slug collision: append a short random suffix.
        if await self.orgs.get_by_slug(slug) is not None:
            slug = with_suffix(slug)
        org = await self.orgs.create(name=org_name, slug=slug, org_type=org_type)

        # 3. owner role lookup (system roles are seeded once at boot)
        owner_role = await self.roles.get_system_by_slug("owner")
        if owner_role is None:
            raise RuntimeError(
                "system role 'owner' missing — run seed_roles.py before provisioning"
            )

        # 4. membership
        await self.memberships.create(
            organization_id=org.id, user_id=user_id, role_id=owner_role.id
        )

        # 5. audit
        await self.audit.record(
            action="user.registered",
            organization_id=org.id,
            actor_user_id=user_id,
            actor_type="system",
            target_type="user",
            target_id=str(user_id),
            metadata={
                "email": _mask_email(email),
                "org_id": str(org.id),
                "via": "auth-service.event",
            },
        )
        await self.audit.record(
            action="organization.created",
            organization_id=org.id,
            actor_user_id=user_id,
            actor_type="system",
            target_type="organization",
            target_id=str(org.id),
            metadata={"name": org_name, "type": org_type},
        )


def _mask_email(email: str) -> str:
    if "@" not in email:
        return "[INVALID_EMAIL]"
    local, _, domain = email.partition("@")
    masked_local = (local[:3] + "***") if len(local) > 3 else "***"
    return f"{masked_local}@{domain}"
