"""Google Public DNS DoH tool (passive)."""

from __future__ import annotations

from typing import ClassVar

from osint_common.engines.base import (
    TargetRef,
    TargetType,
    ToolContext,
    ToolResult,
)

from ._doh_common import fetch_doh


class GoogleDohTool:
    slug: ClassVar[str] = "google_doh"
    name: ClassVar[str] = "Google Public DNS (DoH)"
    publisher: ClassVar[str] = "Google LLC"
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"dns.google"})
    passive: ClassVar[bool] = True
    free: ClassVar[bool] = True
    rate_limit_key: ClassVar[str] = "doh:google"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})
    # Catalogue metadata for the OSINT Framework UI
    description: ClassVar[str] = (
        "Résolution DNS via DNS-over-HTTPS chez Google Public DNS (8.8.8.8). "
        "Sert de second résolveur indépendant pour la concordance — un même "
        "enregistrement retourné par Cloudflare ET Google est considéré fiable."
    )
    homepage_url: ClassVar[str] = "https://developers.google.com/speed/public-dns/docs/doh/json"
    repository_url: ClassVar[str | None] = None
    license: ClassVar[str] = "Service Google (gratuit, sans clé)"
    maintenance_status: ClassVar[str] = "active"
    last_update: ClassVar[str] = "2024-06-01"

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult:
        return await fetch_doh(
            tool_slug=self.slug,
            base_url="https://dns.google/resolve",
            # dns.google returns application/x-javascript by default unless
            # you ask for JSON explicitly.
            extra_headers={"Accept": "application/json"},
            domain=target.value,
            http=ctx.http,
        )
