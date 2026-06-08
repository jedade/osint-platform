"""Score DTOs — security score per scan + trend per target."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ScanScoreDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    scan_id: UUID
    target_id: UUID
    total: int
    grade: str
    breakdown_json: dict
    penalties_json: list
    rubric_version: str
    computed_at: datetime


class ScoreHistoryPointDTO(BaseModel):
    """Compact row for the trend curve (no penalties detail)."""

    model_config = ConfigDict(extra="forbid")
    scan_id: UUID
    total: int
    grade: str
    computed_at: datetime
