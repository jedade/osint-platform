"""Organization memberships."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import (
    Organization,
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
)


class MembershipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, organization_id: UUID, user_id: UUID) -> OrganizationMembership | None:
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user_id,
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def create(
        self, *, organization_id: UUID, user_id: UUID, role_id: UUID
    ) -> OrganizationMembership:
        row = OrganizationMembership(
            id=uuid4(),
            organization_id=organization_id,
            user_id=user_id,
            role_id=role_id,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def list_for_org(self, organization_id: UUID) -> list[OrganizationMembership]:
        stmt = (
            select(OrganizationMembership)
            .where(OrganizationMembership.organization_id == organization_id)
            .order_by(OrganizationMembership.joined_at)
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def list_orgs_for_user(self, user_id: UUID) -> list[tuple[Organization, Role]]:
        stmt = (
            select(Organization, Role)
            .join(OrganizationMembership, OrganizationMembership.organization_id == Organization.id)
            .join(Role, Role.id == OrganizationMembership.role_id)
            .where(OrganizationMembership.user_id == user_id)
            .order_by(Organization.name)
        )
        return [(o, r) for o, r in (await self._s.execute(stmt)).all()]

    async def update_role(self, membership_id: UUID, *, role_id: UUID) -> None:
        row = await self._s.get(OrganizationMembership, membership_id)
        if row is not None:
            row.role_id = role_id

    async def remove(self, organization_id: UUID, user_id: UUID) -> None:
        await self._s.execute(
            delete(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == user_id,
            )
        )

    async def permissions_for(
        self, organization_id: UUID, user_id: UUID
    ) -> tuple[Role | None, list[str]]:
        """Return (role, [permission slugs]) for this user in this org."""
        membership = await self.get(organization_id, user_id)
        if membership is None:
            return None, []
        role = await self._s.get(Role, membership.role_id)
        stmt = (
            select(Permission.slug)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == membership.role_id)
        )
        slugs = [s for (s,) in (await self._s.execute(stmt)).all()]
        return role, slugs
