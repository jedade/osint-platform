"""Pydantic schema for the recon.subdomains engine output."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class Subdomain(BaseModel):
    """One discovered subdomain (FQDN). Wildcards are kept (e.g. `*.foo.com`)
    so the SPA can flag them — they often indicate misconfigured PaaS."""

    model_config = ConfigDict(extra="forbid")

    value: str
    # Tools that reported this entry. ≥ 2 = high-confidence concordance.
    sources: list[str]


class SubdomainsOutput(BaseModel):
    """Engine-level result for recon.subdomains."""

    model_config = ConfigDict(extra="forbid")

    target: str
    subdomains: list[Subdomain]
    queried_at: datetime
    tools_used: list[str]
    # Convenience aggregates the SPA reads without re-counting client-side.
    total_unique: int
    wildcard_count: int
