"""Family + Engine registry repos. Read-only at the HTTP layer — populated by
the `seed_engines` script that introspects the SDK and inserts metadata."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import Engine, Family


class FamilyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_enabled(self) -> list[Family]:
        stmt = select(Family).where(Family.enabled.is_(True)).order_by(Family.slug)
        return list((await self._s.execute(stmt)).scalars().all())

    async def get(self, slug: str) -> Family | None:
        return await self._s.get(Family, slug)

    async def upsert(self, *, slug: str, name: str, description: str | None) -> Family:
        existing = await self.get(slug)
        if existing is not None:
            existing.name = name
            existing.description = description
            return existing
        row = Family(slug=slug, name=name, description=description)
        self._s.add(row)
        await self._s.flush()
        return row


class EngineRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_enabled(self, *, family: str | None = None) -> list[Engine]:
        stmt = select(Engine).where(Engine.enabled.is_(True)).order_by(Engine.slug)
        if family is not None:
            stmt = stmt.where(Engine.family_slug == family)
        return list((await self._s.execute(stmt)).scalars().all())

    async def get(self, slug: str) -> Engine | None:
        return await self._s.get(Engine, slug)

    async def upsert(
        self,
        *,
        slug: str,
        family_slug: str,
        name: str,
        description: str | None,
        version: str,
        target_types: list[str],
        output_schema_json: dict,
        tools_json: list,
        passive_only: bool = True,
    ) -> Engine:
        existing = await self.get(slug)
        if existing is not None:
            existing.family_slug = family_slug
            existing.name = name
            existing.description = description
            existing.version = version
            existing.target_types = target_types
            existing.output_schema_json = output_schema_json
            existing.tools_json = tools_json
            existing.passive_only = passive_only
            return existing
        row = Engine(
            slug=slug,
            family_slug=family_slug,
            name=name,
            description=description,
            version=version,
            target_types=target_types,
            output_schema_json=output_schema_json,
            tools_json=tools_json,
            passive_only=passive_only,
        )
        self._s.add(row)
        await self._s.flush()
        return row
