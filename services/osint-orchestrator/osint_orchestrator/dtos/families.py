"""DTOs for the OSINT family + engine catalogue."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FamilyDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    slug: str
    name: str
    description: str | None = None
    enabled: bool


class ToolMetaDTO(BaseModel):
    # Tools seeded before the optional-metadata refactor may have JSON without
    # these fields. ConfigDict(extra="ignore") tolerates older shapes; the
    # default=None on optional fields gives them a clean fallback.
    model_config = ConfigDict(extra="ignore")
    slug: str
    name: str
    publisher: str
    free: bool
    passive: bool
    # Optional catalogue metadata — null on first-party services that aren't
    # OSS projects (e.g. Cloudflare/Google DoH have no GitHub repo).
    description: str | None = None
    homepage_url: str | None = None
    repository_url: str | None = None
    license: str | None = None
    maintenance_status: str | None = None  # "active" | "maintenance" | "deprecated"
    last_update: str | None = None  # ISO date string


class EngineDTO(BaseModel):
    """Catalog metadata. Output schema is exposed as a serialised JSON Schema
    so the SPA can pre-validate, generate forms, etc."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)
    slug: str
    family_slug: str
    name: str
    description: str | None = None
    version: str
    status: str
    passive_only: bool
    target_types: list[str]
    tools: list[ToolMetaDTO]
    output_schema: dict
    created_at: datetime
