"""Target CRUD — tenant-scoped (every call carries org_id)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from osint_common.errors import ConflictError
from osint_orchestrator.db.models import Target


class TargetRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_for_org(
        self, org_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> list[Target]:
        stmt = (
            select(Target)
            .where(Target.org_id == org_id, Target.archived_at.is_(None))
            .order_by(Target.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def get(self, target_id: UUID, *, org_id: UUID | None = None) -> Target | None:
        row = await self._s.get(Target, target_id)
        if row is None or row.archived_at is not None:
            return None
        if org_id is not None and row.org_id != org_id:
            # BOLA guard — same shape as iam-service: caller should map to 404.
            return None
        return row

    async def create(
        self,
        *,
        org_id: UUID,
        type: str,
        value: str,
        created_by: UUID,
        tags: list[str] | None = None,
    ) -> Target:
        row = Target(
            org_id=org_id,
            type=type,
            value=value.strip(),
            tags=tags or [],
            created_by=created_by,
        )
        self._s.add(row)
        try:
            await self._s.flush()
        except IntegrityError as e:
            await self._s.rollback()
            raise ConflictError("a target with this (type, value) already exists") from e
        return row
