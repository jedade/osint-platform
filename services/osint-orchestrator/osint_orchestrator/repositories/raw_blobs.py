"""Raw evidence blobs — small JSON / DNS messages persisted for citation."""

from __future__ import annotations

import hashlib
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import RawBlob


class RawBlobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        scan_run_id: UUID,
        tool_slug: str,
        fetched_at: datetime,
        content_type: str,
        content: bytes,
        citation_label: str,
    ) -> RawBlob:
        row = RawBlob(
            scan_run_id=scan_run_id,
            tool_slug=tool_slug,
            fetched_at=fetched_at,
            content_type=content_type,
            content_sha256=hashlib.sha256(content).hexdigest(),
            content_bytes=len(content),
            content=content,
            citation_label=citation_label,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def list_for_run(self, scan_run_id: UUID) -> list[RawBlob]:
        stmt = select(RawBlob).where(RawBlob.scan_run_id == scan_run_id)
        return list((await self._s.execute(stmt)).scalars().all())
