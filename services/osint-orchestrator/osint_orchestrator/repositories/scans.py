"""Scan + ScanRun creation/queries. Status transitions are owned by the runner."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import Scan, ScanRun, ScanRunStatus, ScanStatus


class ScanRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_for_org(self, org_id: UUID, *, limit: int = 50) -> list[Scan]:
        stmt = (
            select(Scan)
            .where(Scan.org_id == org_id)
            .order_by(Scan.requested_at.desc())
            .limit(limit)
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def get(self, scan_id: UUID, *, org_id: UUID | None = None) -> Scan | None:
        row = await self._s.get(Scan, scan_id)
        if row is None:
            return None
        if org_id is not None and row.org_id != org_id:
            return None
        return row

    async def create(
        self,
        *,
        org_id: UUID,
        target_id: UUID,
        profile: str,
        engine_slugs: list[str],
        requested_by: UUID,
    ) -> Scan:
        row = Scan(
            org_id=org_id,
            target_id=target_id,
            profile=profile,
            requested_engine_slugs=engine_slugs,
            requested_by=requested_by,
            status=ScanStatus.QUEUED.value,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def mark_running(self, scan_id: UUID) -> None:
        row = await self._s.get(Scan, scan_id)
        if row is not None:
            row.status = ScanStatus.RUNNING.value
            row.started_at = datetime.now(timezone.utc)

    async def mark_status(self, scan_id: UUID, status: ScanStatus, *, error: str | None = None) -> None:
        row = await self._s.get(Scan, scan_id)
        if row is None:
            return
        row.status = status.value
        if status in (ScanStatus.COMPLETED, ScanStatus.FAILED, ScanStatus.CANCELLED):
            row.finished_at = datetime.now(timezone.utc)
        if error is not None:
            row.error_summary = error

    async def latest_completed_per_target(
        self, org_id: UUID,
    ) -> list[tuple[Scan, list[ScanRun]]]:
        """For each target in the org that has at least one completed scan,
        return (latest_scan, [done_runs_across_all_engines]).

        Used by the inventory + graph pages. Two-query implementation:
        avoids a CTE / DISTINCT ON to stay portable across PG versions.

        Note: returns ALL `done` runs of the latest scan, regardless of
        engine slug. Earlier versions returned only the DNS run — that
        coupled the inventory shape to one engine and made adding a new
        engine require schema-wide changes. This version is engine-agnostic.
        """
        # Subquery: max(finished_at) per target for completed scans only.
        latest = (
            select(
                Scan.target_id.label("tid"),
                func.max(Scan.finished_at).label("max_fin"),
            )
            .where(Scan.org_id == org_id, Scan.status == ScanStatus.COMPLETED.value)
            .group_by(Scan.target_id)
            .subquery()
        )
        scans_stmt = (
            select(Scan)
            .join(
                latest,
                (Scan.target_id == latest.c.tid)
                & (Scan.finished_at == latest.c.max_fin),
            )
            .where(
                Scan.org_id == org_id,
                Scan.status == ScanStatus.COMPLETED.value,
            )
        )
        scans = list((await self._s.execute(scans_stmt)).scalars().all())
        if not scans:
            return []
        scan_ids = [s.id for s in scans]
        runs_stmt = (
            select(ScanRun)
            .where(
                ScanRun.scan_id.in_(scan_ids),
                ScanRun.status == ScanRunStatus.DONE.value,
            )
        )
        runs = list((await self._s.execute(runs_stmt)).scalars().all())
        runs_by_scan: dict[UUID, list[ScanRun]] = {}
        for r in runs:
            runs_by_scan.setdefault(r.scan_id, []).append(r)
        return [(s, runs_by_scan.get(s.id, [])) for s in scans]
