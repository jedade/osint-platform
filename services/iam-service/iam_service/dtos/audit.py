"""Audit log DTO."""

from __future__ import annotations

from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AuditLogDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    organization_id: UUID | None = None
    actor_user_id: UUID | None = None
    actor_type: str
    action: str
    target_type: str | None = None
    target_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict, alias="metadata_")
    # PG INET column → SQLAlchemy gives us an IPv4Address/IPv6Address object
    # at validation time. We coerce to str so JSON serialisation is
    # transparent for the SPA (which just wants "172.18.0.1").
    ip_address: str | None = None
    severity: str
    created_at: datetime

    @field_validator("ip_address", mode="before")
    @classmethod
    def _coerce_ip(cls, v: object) -> str | None:
        if v is None:
            return None
        if isinstance(v, (IPv4Address, IPv6Address)):
            return str(v)
        return v  # type: ignore[return-value]  # already a string or invalid; let pydantic complain
