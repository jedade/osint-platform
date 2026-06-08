"""Membership orchestration: change roles, remove members.

Invariant: an org MUST always have at least one owner. Removing the last
owner is refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from osint_common.errors import BusinessRuleError, ConflictError, NotFoundError

from iam_service.domain.audit_service import AuditService
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.roles import RoleRepository


@dataclass(slots=True)
class MembershipService:
    memberships: MembershipRepository
    roles: RoleRepository
    audit: AuditService

    async def list_members(self, organization_id: UUID):
        return await self.memberships.list_for_org(organization_id)

    async def assign_role(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        new_role_id: UUID,
        actor_user_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        membership = await self.memberships.get(organization_id, user_id)
        if membership is None:
            raise NotFoundError("membership")
        new_role = await self.roles.get(new_role_id)
        if new_role is None:
            raise NotFoundError("role")
        # If new_role is custom, it must belong to this org
        if new_role.organization_id is not None and new_role.organization_id != organization_id:
            raise NotFoundError("role")

        # Invariant: don't strip the last owner.
        await self._guard_last_owner(organization_id, user_id, leaving=False, new_role_slug=new_role.slug)

        old_role_id = membership.role_id
        await self.memberships.update_role(membership.id, role_id=new_role_id)
        await self.audit.record(
            action="role.assigned",
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            target_type="user",
            target_id=str(user_id),
            metadata={"from_role_id": str(old_role_id), "to_role_id": str(new_role_id)},
            ip=ip,
            user_agent=user_agent,
        )

    async def remove(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        actor_user_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        membership = await self.memberships.get(organization_id, user_id)
        if membership is None:
            raise NotFoundError("membership")
        await self._guard_last_owner(organization_id, user_id, leaving=True)

        await self.memberships.remove(organization_id, user_id)
        await self.audit.record(
            action="membership.revoked",
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            target_type="user",
            target_id=str(user_id),
            metadata={},
            severity="warning",
            ip=ip,
            user_agent=user_agent,
        )

    async def _guard_last_owner(
        self,
        organization_id: UUID,
        user_id: UUID,
        *,
        leaving: bool,
        new_role_slug: str | None = None,
    ) -> None:
        """Raise if the action would remove the last owner of the org."""
        memberships = await self.memberships.list_for_org(organization_id)
        owner_role = await self.roles.get_system_by_slug("owner")
        if owner_role is None:
            raise BusinessRuleError("owner role missing in catalogue")

        owner_memberships = [m for m in memberships if m.role_id == owner_role.id]
        if not owner_memberships:
            return  # already broken; not our job to repair, but don't make it worse
        is_owner = any(m.user_id == user_id for m in owner_memberships)
        if not is_owner:
            return

        if leaving and len(owner_memberships) == 1:
            raise BusinessRuleError("cannot remove the last owner of the organization")
        if not leaving and new_role_slug != "owner" and len(owner_memberships) == 1:
            raise BusinessRuleError(
                "cannot demote the last owner; promote another member first"
            )
