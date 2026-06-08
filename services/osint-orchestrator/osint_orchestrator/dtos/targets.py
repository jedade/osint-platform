"""Target DTOs."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TargetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(..., max_length=16, description="domain|ip|email|org|person")
    value: str = Field(..., min_length=1, max_length=512)
    tags: list[str] = Field(default_factory=list)


class TargetDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    org_id: UUID
    type: str
    value: str
    tags: list[str]
    created_by: UUID
    created_at: datetime
