"""Findings — emitted by the aggregator after all scan_runs of a scan finish."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import Finding


class FindingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_for_scan(self, scan_id: UUID) -> list[Finding]:
        stmt = (
            select(Finding)
            .where(Finding.scan_id == scan_id)
            .order_by(Finding.severity, Finding.title)
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def create(
        self,
        *,
        scan_id: UUID,
        engine_slug: str,
        severity: str,
        title: str,
        description_md: str,
        confidence_score: float,
        confidence_tier: str,
        source_blob_ids: list[UUID],
    ) -> Finding:
        row = Finding(
            scan_id=scan_id,
            engine_slug=engine_slug,
            severity=severity,
            title=title,
            description_md=description_md,
            confidence_score=confidence_score,
            confidence_tier=confidence_tier,
            source_blob_ids=source_blob_ids,
        )
        self._s.add(row)
        await self._s.flush()
        return row
