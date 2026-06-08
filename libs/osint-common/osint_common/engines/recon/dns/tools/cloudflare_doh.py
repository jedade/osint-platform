"""Cloudflare DNS-over-HTTPS tool (passive)."""

from __future__ import annotations

from typing import ClassVar

from osint_common.engines.base import (
    TargetRef,
    TargetType,
    ToolContext,
    ToolResult,
)

from ._doh_common import fetch_doh


class CloudflareDohTool:
    slug: ClassVar[str] = "cloudflare_doh"
    name: ClassVar[str] = "Cloudflare DoH"
    publisher: ClassVar[str] = "Cloudflare, Inc."
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"cloudflare-dns.com"})
    passive: ClassVar[bool] = True
    free: ClassVar[bool] = True
    rate_limit_key: ClassVar[str] = "doh:cloudflare"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})
    # Catalogue metadata for the OSINT Framework UI
    description: ClassVar[str] = (
        "Résolution DNS via DNS-over-HTTPS chiffrée (RFC 8484) chez "
        "Cloudflare. Le service public 1.1.1.1 répond en JSON ; chaque "
        "requête est anonymisée et indépendante du résolveur système."
    )
    homepage_url: ClassVar[str] = (
        "https://developers.cloudflare.com/1.1.1.1/encryption/dns-over-https/"
    )
    repository_url: ClassVar[str | None] = None  # Service-as-API, pas de code source ouvert
    license: ClassVar[str] = "Service Cloudflare (gratuit, sans clé)"
    maintenance_status: ClassVar[str] = "active"
    last_update: ClassVar[str] = "2024-09-01"  # dernière révision de l'API DoH publique

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult:
        return await fetch_doh(
            tool_slug=self.slug,
            base_url="https://cloudflare-dns.com/dns-query",
            extra_headers={"Accept": "application/dns-json"},
            domain=target.value,
            http=ctx.http,
        )
