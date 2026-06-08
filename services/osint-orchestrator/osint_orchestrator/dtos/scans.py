"""Scan DTOs."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ScanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_id: UUID
    profile: str = Field(default="standard", description="quick|standard|deep")
    engine_slugs: list[str] = Field(..., min_length=1, max_length=50)


class ScanRunDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    scan_id: UUID
    engine_slug: str
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    normalized_output_json: dict | None = None
    tools_called_json: list | None = None
    error_msg: str | None = None


class ScanDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    org_id: UUID
    target_id: UUID
    profile: str
    status: str
    requested_engine_slugs: list[str]
    requested_by: UUID
    requested_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_summary: str | None = None


class ScanDetailDTO(BaseModel):
    """ScanDTO + nested runs (used by GET /scans/{id})."""

    model_config = ConfigDict(extra="forbid")
    scan: ScanDTO
    runs: list[ScanRunDTO]


class ScanCreatedDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scan_id: UUID
    status: str
    engine_count: int
