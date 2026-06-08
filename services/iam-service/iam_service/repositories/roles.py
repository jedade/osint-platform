"""Roles + role_permissions."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import Permission, Role, RolePermission


class RoleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, role_id: UUID) -> Role | None:
        return await self._s.get(Role, role_id)

    async def get_system_by_slug(self, slug: str) -> Role | None:
        stmt = select(Role).where(Role.is_system.is_(True), Role.slug == slug)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def get_org_role(self, organization_id: UUID, slug: str) -> Role | None:
        stmt = select(Role).where(Role.organization_id == organization_id, Role.slug == slug)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def list_for_org(self, organization_id: UUID) -> list[Role]:
        """All roles available for an org = system roles + custom roles for that org."""
        stmt = select(Role).where(
            (Role.organization_id == organization_id) | (Role.is_system.is_(True))
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def create_system(self, *, slug: str, name: str, description: str | None = None) -> Role:
        row = Role(
            id=uuid4(),
            organization_id=None,
            slug=slug,
            name=name,
            description=description,
            is_system=True,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def create_custom(
        self,
        *,
        organization_id: UUID,
        slug: str,
        name: str,
        description: str | None = None,
    ) -> Role:
        row = Role(
            id=uuid4(),
            organization_id=organization_id,
            slug=slug,
            name=name,
            description=description,
            is_system=False,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def replace_permissions(self, role_id: UUID, permission_ids: list[UUID]) -> None:
        await self._s.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        for pid in permission_ids:
            self._s.add(RolePermission(role_id=role_id, permission_id=pid))
        await self._s.flush()

    async def list_permissions(self, role_id: UUID) -> list[Permission]:
        stmt = (
            select(Permission)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
            .order_by(Permission.category, Permission.slug)
        )
        return list((await self._s.execute(stmt)).scalars().all())
