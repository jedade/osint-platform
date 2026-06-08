"""Pagination primitives."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

# Server-side hard caps. NEVER bypass these even if the client asks for more.
DEFAULT_LIMIT = 20
MAX_LIMIT = 100

T = TypeVar("T")


class PageParams(BaseModel):
    """Query parameters for paginated list endpoints."""

    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT, description="Items per page (max 100)")
    offset: int = Field(default=0, ge=0, le=10_000, description="Items to skip")


class Page(BaseModel, Generic[T]):
    """Envelope returned by list endpoints."""

    model_config = ConfigDict(extra="forbid")

    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=MAX_LIMIT)
    offset: int = Field(ge=0)

    @property
    def has_next(self) -> bool:
        return self.offset + len(self.items) < self.total

    @property
    def has_prev(self) -> bool:
        return self.offset > 0
