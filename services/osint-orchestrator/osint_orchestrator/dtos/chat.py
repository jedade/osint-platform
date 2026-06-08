"""Chat DTOs — user ↔ LLM conversation about one specific scan."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ChatMessageDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    scan_id: UUID
    user_id: UUID | None = None  # null for assistant
    role: str  # 'user' | 'assistant'
    content_md: str
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    latency_ms: int | None = None
    created_at: datetime


class ChatSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Cap input length so a runaway prompt can't burn the free-tier quota.
    message: str = Field(..., min_length=1, max_length=4000)


class ChatSendResponse(BaseModel):
    """Returns BOTH messages so the SPA can append without a second GET."""

    model_config = ConfigDict(extra="forbid")
    user_message: ChatMessageDTO
    assistant_message: ChatMessageDTO
