"""Report DTOs — the AI-generated narrative for a completed scan.

A `Report` is one document per scan in 'narrative' format. `citations_json`
maps `[^src_N]` markers in `body_md` to the underlying scan_run or engine,
so the SPA can scroll/highlight when a user clicks a citation.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CitationDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    marker: str  # e.g. "src_1"
    source_type: str  # 'scan_run' | 'engine'
    source_id: str  # UUID for scan_run, slug for engine
    label: str  # human label shown when hovering / in the bottom drawer


class ReportDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    scan_id: UUID
    format: str
    body_md: str
    exec_summary_md: str | None = None
    citations_json: list[dict]
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    generated_at: datetime
    regenerated_at: datetime | None = None


class ReportStatusDTO(BaseModel):
    """Lightweight poll endpoint payload — tells the SPA whether to retry."""

    model_config = ConfigDict(extra="forbid")
    scan_id: UUID
    ready: bool
    reason: str | None = None  # 'scan_not_complete' | 'generating' | 'llm_failed'
