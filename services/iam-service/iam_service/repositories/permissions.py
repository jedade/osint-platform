"""Permissions catalogue access (read-only at runtime)."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import Permission


class PermissionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_all(self) -> list[Permission]:
        stmt = select(Permission).order_by(Permission.category, Permission.slug)
        return list((await self._s.execute(stmt)).scalars().all())

    async def get_by_slug(self, slug: str) -> Permission | None:
        stmt = select(Permission).where(Permission.slug == slug)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def upsert(self, *, slug: str, category: str, description: str) -> Permission:
        existing = await self.get_by_slug(slug)
        if existing is not None:
            existing.category = category
            existing.description = description
            return existing
        row = Permission(id=uuid4(), slug=slug, category=category, description=description)
        self._s.add(row)
        await self._s.flush()
        return row

    async def get_many_by_slugs(self, slugs: list[str]) -> list[Permission]:
        stmt = select(Permission).where(Permission.slug.in_(slugs))
        return list((await self._s.execute(stmt)).scalars().all())
