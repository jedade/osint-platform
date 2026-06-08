"""Organizations CRUD."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import Organization


class OrganizationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get(self, org_id: UUID) -> Organization | None:
        return await self._s.get(Organization, org_id)

    async def get_by_slug(self, slug: str) -> Organization | None:
        stmt = select(Organization).where(Organization.slug == slug)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def create(
        self,
        *,
        name: str,
        slug: str,
        org_type: str = "personal",
        org_id: UUID | None = None,
        **extra: Any,
    ) -> Organization:
        row = Organization(
            id=org_id or uuid4(),
            name=name,
            slug=slug,
            type=org_type,
            **extra,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def update(
        self,
        org_id: UUID,
        *,
        patch: dict[str, Any],
    ) -> Organization | None:
        row = await self.get(org_id)
        if row is None:
            return None
        for k, v in patch.items():
            if v is None:
                continue
            if not hasattr(row, k):
                continue
            setattr(row, k, v)
        return row

    async def soft_delete(self, org_id: UUID) -> None:
        row = await self.get(org_id)
        if row is None:
            return
        row.deleted_at = datetime.now(timezone.utc)
