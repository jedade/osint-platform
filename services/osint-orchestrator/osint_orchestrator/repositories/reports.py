"""Report rows — one narrative MD per scan."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from osint_orchestrator.db.models import Report


class ReportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_scan(self, scan_id: UUID) -> Report | None:
        stmt = select(Report).where(Report.scan_id == scan_id).limit(1)
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def upsert(
        self,
        *,
        scan_id: UUID,
        body_md: str,
        exec_summary_md: str | None,
        citations_json: list,
        provider: str,
        model: str,
        prompt_version: str,
    ) -> Report:
        """Replace any prior report for this scan (re-generation case)."""
        existing = await self.get_by_scan(scan_id)
        if existing is None:
            row = Report(
                scan_id=scan_id,
                format="narrative",
                body_md=body_md,
                exec_summary_md=exec_summary_md,
                citations_json=citations_json,
                provider=provider,
                model=model,
                prompt_version=prompt_version,
            )
            self._s.add(row)
            await self._s.flush()
            return row
        existing.body_md = body_md
        existing.exec_summary_md = exec_summary_md
        existing.citations_json = citations_json
        existing.provider = provider
        existing.model = model
        existing.prompt_version = prompt_version
        existing.regenerated_at = datetime.now(timezone.utc)
        return existing
