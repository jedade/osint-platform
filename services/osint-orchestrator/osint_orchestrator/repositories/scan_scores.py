"""ScanScore rows — append-only per scan, queryable by target for trends."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import ScanScore


class ScanScoreRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_scan(self, scan_id: UUID) -> ScanScore | None:
        stmt = select(ScanScore).where(ScanScore.scan_id == scan_id).limit(1)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def upsert(
        self,
        *,
        scan_id: UUID,
        org_id: UUID,
        target_id: UUID,
        total: int,
        grade: str,
        breakdown_json: dict,
        penalties_json: list,
        rubric_version: str,
    ) -> ScanScore:
        existing = await self.get_by_scan(scan_id)
        if existing is None:
            row = ScanScore(
                scan_id=scan_id,
                org_id=org_id,
                target_id=target_id,
                total=total,
                grade=grade,
                breakdown_json=breakdown_json,
                penalties_json=penalties_json,
                rubric_version=rubric_version,
            )
            self._s.add(row)
            await self._s.flush()
            return row
        existing.total = total
        existing.grade = grade
        existing.breakdown_json = breakdown_json
        existing.penalties_json = penalties_json
        existing.rubric_version = rubric_version
        return existing

    async def list_for_target(
        self,
        target_id: UUID,
        *,
        org_id: UUID,
        limit: int = 30,
    ) -> list[ScanScore]:
        """Most-recent scores for ONE target — powers the trend curve."""
        stmt = (
            select(ScanScore)
            .where(ScanScore.target_id == target_id, ScanScore.org_id == org_id)
            .order_by(desc(ScanScore.computed_at))
            .limit(limit)
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def latest_per_target(
        self,
        org_id: UUID,
        *,
        limit: int = 50,
    ) -> list[ScanScore]:
        """Latest score per target across the org — dashboard average + list.

        SQL strategy: window function would be ideal but we keep it simple —
        fetch the most-recent N scores and dedupe by target_id in Python.
        With a small N this stays cheap, and the cap protects perf.
        """
        stmt = (
            select(ScanScore)
            .where(ScanScore.org_id == org_id)
            .order_by(desc(ScanScore.computed_at))
            .limit(limit * 4)  # head-room to dedupe
        )
        rows = list((await self._s.execute(stmt)).scalars().all())
        seen: set[UUID] = set()
        out: list[ScanScore] = []
        for r in rows:
            if r.target_id in seen:
                continue
            seen.add(r.target_id)
            out.append(r)
            if len(out) >= limit:
                break
        return out
