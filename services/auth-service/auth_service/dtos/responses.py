"""Common response envelopes."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ErrorPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., description="Stable machine-readable error code.")
    message: str = Field(..., description="Generic human-readable message.")
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: UUID
    timestamp: datetime
    docs_url: str | None = None


class ErrorEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: ErrorPayload


class SimpleMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str
