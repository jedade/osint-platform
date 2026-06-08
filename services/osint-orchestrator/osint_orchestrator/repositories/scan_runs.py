"""ScanRun rows — one per (scan × engine). Holds normalized output + tool calls."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import ScanRun, ScanRunStatus


class ScanRunRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create_batch(
        self,
        *,
        scan_id: UUID,
        engine_slugs: list[str],
    ) -> list[ScanRun]:
        rows = [
            ScanRun(scan_id=scan_id, engine_slug=s, status=ScanRunStatus.QUEUED.value)
            for s in engine_slugs
        ]
        self._s.add_all(rows)
        await self._s.flush()
        return rows

    async def list_for_scan(self, scan_id: UUID) -> list[ScanRun]:
        stmt = select(ScanRun).where(ScanRun.scan_id == scan_id).order_by(ScanRun.engine_slug)
        return list((await self._s.execute(stmt)).scalars().all())

    async def get(self, run_id: UUID) -> ScanRun | None:
        return await self._s.get(ScanRun, run_id)

    async def mark_running(self, run_id: UUID) -> None:
        row = await self._s.get(ScanRun, run_id)
        if row is not None:
            row.status = ScanRunStatus.RUNNING.value
            row.started_at = datetime.now(timezone.utc)

    async def mark_done(
        self,
        run_id: UUID,
        *,
        normalized_output_json: dict | None,
        tools_called_json: list,
        duration_ms: int,
    ) -> None:
        row = await self._s.get(ScanRun, run_id)
        if row is None:
            return
        row.status = ScanRunStatus.DONE.value
        row.finished_at = datetime.now(timezone.utc)
        row.duration_ms = duration_ms
        row.normalized_output_json = normalized_output_json
        row.tools_called_json = tools_called_json

    async def mark_failed(self, run_id: UUID, *, error: str, duration_ms: int | None = None) -> None:
        row = await self._s.get(ScanRun, run_id)
        if row is None:
            return
        row.status = ScanRunStatus.FAILED.value
        row.finished_at = datetime.now(timezone.utc)
        row.duration_ms = duration_ms
        row.error_msg = error
