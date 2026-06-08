"""RDAP tool — passive WHOIS via the RDAP protocol (RFC 9082 / 9083).

RDAP is the structured JSON/HTTPS successor to port-43 WHOIS. We query
`rdap.org`, a registry-agnostic bootstrap redirector, which 302-redirects to
the authoritative registry/registrar RDAP server for the domain's TLD. The
registration data therefore comes from the REGISTRY (an intermediary) — never
from the target domain itself, keeping the lookup strictly passive.

Why this is OSINT-passive:
- We query the registry's RDAP service, NOT the target's infrastructure.
- Registration data is public-by-design (the WHOIS/RDAP system).
- No API key, no auth.

Failure handling is done IN-TOOL (same pattern as crt.sh): network errors,
timeouts, 404 (domain not found) and redacted registrants are caught and
returned as a structured "not available" / "redacted" ToolResult with
soft_errors — so the engine always emits a typed WhoisOutput instead of the
runner marking the tool failed (which would produce no output at all).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, ClassVar

from osint_common.engines.base import (
    RawSource,
    TargetRef,
    TargetType,
    ToolContext,
    ToolResult,
)

# Placeholder values registries put in the registrant *name* field when the
# identity is redacted. Matched as a whole value or a leading phrase (with a
# word boundary) — never as a loose substring — so a legitimate organisation
# whose name merely contains a word like "privacy" (e.g. the NGO "Privacy
# International") is NOT misread as redacted.
_REDACTED_PLACEHOLDERS = (
    "redacted",
    "redacted for privacy",
    "redacted for gdpr",
    "data protected",
    "data redacted",
    "non-public data",
    "not disclosed",
    "withheld for privacy",
    "privacy protected",
    "gdpr masked",
    "statutory masking enabled",
)

# Cap the persisted raw blob so a verbose RDAP record can't bloat the audit row.
_MAX_RAW = 256 * 1024


class RdapTool:
    slug: ClassVar[str] = "rdap"
    name: ClassVar[str] = "RDAP (registry WHOIS)"
    publisher: ClassVar[str] = "rdap.org / registres"
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"rdap.org"})
    passive: ClassVar[bool] = True
    free: ClassVar[bool] = True
    rate_limit_key: ClassVar[str] = "whois:rdap"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})

    # Catalogue metadata for the OSINT Framework UI
    description: ClassVar[str] = (
        "Interrogation WHOIS via le protocole RDAP (RFC 9083), le successeur "
        "JSON/HTTPS du WHOIS port 43. La requête passe par rdap.org qui "
        "redirige vers le serveur RDAP autoritaire du registre : on récupère "
        "registrar, dates (création/expiration/mise à jour), serveurs de noms "
        "et codes de statut. Les données proviennent du registre, jamais de la "
        "cible — la reconnaissance reste 100 % passive."
    )
    homepage_url: ClassVar[str] = "https://about.rdap.org/"
    repository_url: ClassVar[str | None] = None  # service public, pas de code source
    license: ClassVar[str] = "RDAP public via rdap.org (gratuit, sans clé)"
    maintenance_status: ClassVar[str] = "active"
    last_update: ClassVar[str] = "2026-06-08"

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult:
        domain = target.value.strip().lower().rstrip(".")
        url = f"https://rdap.org/domain/{domain}"
        soft_errors: list[str] = []

        try:
            resp = await ctx.http.get(
                url,
                headers={
                    "Accept": "application/rdap+json",
                    "User-Agent": "OSINTIA defensive recon",
                },
                timeout=20.0,
                # rdap.org 302-redirects to the authoritative registry RDAP
                # server (an intermediary — never the target).
                follow_redirects=True,
            )
        except Exception as e:
            soft_errors.append(f"rdap fetch failed: {type(e).__name__}")
            return self._unavailable(url, soft_errors)

        if resp.status_code == 404:
            soft_errors.append("domain not found in registry (RDAP 404)")
            return self._unavailable(url, soft_errors, status_code=404)
        if resp.status_code != 200:
            soft_errors.append(f"RDAP HTTP {resp.status_code}")
            return self._unavailable(url, soft_errors, status_code=resp.status_code)

        try:
            body_bytes = resp.content
            doc = resp.json()
        except Exception as e:
            soft_errors.append(f"RDAP parse failed: {type(e).__name__}")
            return self._unavailable(url, soft_errors, status_code=200)

        if not isinstance(doc, dict):
            soft_errors.append("RDAP response is not an object")
            return self._unavailable(url, soft_errors, status_code=200)

        normalized = _parse_rdap(doc)
        raw_sources = [
            RawSource(
                tool_slug=self.slug,
                fetched_at=datetime.now(UTC),
                content_type="application/rdap+json",
                content=body_bytes[:_MAX_RAW],
                citation_label=f"rdap:{domain}",
            ),
        ]
        return ToolResult(
            normalized=normalized,
            raw_sources=raw_sources,
            tool_metadata={"url": url, "status_code": 200},
            soft_errors=soft_errors,
        )

    def _unavailable(
        self,
        url: str,
        soft_errors: list[str],
        *,
        status_code: int | None = None,
    ) -> ToolResult:
        """A structured 'no data' result — keeps the engine from crashing."""
        meta: dict[str, Any] = {"url": url}
        if status_code is not None:
            meta["status_code"] = status_code
        return ToolResult(
            normalized={
                "available": False,
                "privacy_protected": False,
                "registrar": None,
                "registrant": None,
                "created_at": None,
                "expires_at": None,
                "updated_at": None,
                "nameservers": [],
                "status_codes": [],
            },
            raw_sources=[],
            tool_metadata=meta,
            soft_errors=soft_errors,
        )


# ---------------------------------------------------------------------------
# RDAP parsing (RFC 9083)
# ---------------------------------------------------------------------------
def _parse_rdap(doc: dict[str, Any]) -> dict[str, Any]:
    """Map an RDAP domain object onto the engine's normalized fields."""
    events = {
        e.get("eventAction"): e.get("eventDate")
        for e in doc.get("events") or []
        if isinstance(e, dict)
    }
    created_at = _parse_date(events.get("registration"))
    expires_at = _parse_date(events.get("expiration"))
    updated_at = _parse_date(
        events.get("last changed") or events.get("last update of RDAP database")
    )

    nameservers: list[str] = []
    for ns in doc.get("nameservers") or []:
        if not isinstance(ns, dict):
            continue
        name = (ns.get("ldhName") or ns.get("unicodeName") or "").strip().lower().rstrip(".")
        if name and name not in nameservers:
            nameservers.append(name)

    status_codes = [str(s) for s in (doc.get("status") or []) if s]

    registrar = _entity_name(doc, "registrar")
    registrant, privacy_protected = _registrant(doc)

    return {
        "available": True,
        "privacy_protected": privacy_protected,
        "registrar": registrar,
        "registrant": registrant,
        "created_at": created_at,
        "expires_at": expires_at,
        "updated_at": updated_at,
        "nameservers": sorted(nameservers),
        "status_codes": status_codes,
    }


def _parse_date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def _iter_entities(doc: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield top-level entities and their immediate sub-entities."""
    for ent in doc.get("entities") or []:
        if not isinstance(ent, dict):
            continue
        yield ent
        for sub in ent.get("entities") or []:
            if isinstance(sub, dict):
                yield sub


def _vcard_fn(ent: dict[str, Any]) -> str | None:
    """Extract the formatted name ("fn") from an RDAP vcardArray."""
    vcard = ent.get("vcardArray")
    if not (isinstance(vcard, list) and len(vcard) == 2 and isinstance(vcard[1], list)):
        return None
    for field in vcard[1]:
        if isinstance(field, list) and len(field) >= 4 and field[0] == "fn":
            value = field[3]
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def _entity_name(doc: dict[str, Any], role: str) -> str | None:
    for ent in _iter_entities(doc):
        if role in (ent.get("roles") or []):
            name = _vcard_fn(ent)
            if name:
                return name
    return None


def _looks_redacted(value: str) -> bool:
    """True only when the name field IS a redaction placeholder.

    Whole-value / leading-phrase match (with a word boundary), not a loose
    substring test: a real registrant whose name happens to contain a word
    like "privacy" or "gdpr" (e.g. the NGO "Privacy International") must NOT
    be treated as redacted.
    """
    low = value.strip().lower().strip(".").strip()
    for marker in _REDACTED_PLACEHOLDERS:
        if low == marker:
            return True
        if low.startswith(marker) and not low[len(marker)].isalnum():
            return True
    return False


def _registrant_name_redacted(doc: dict[str, Any]) -> bool:
    """Whether the RFC 9537 ``redacted`` array specifically hides the
    registrant's NAME.

    The mere presence of a ``redacted`` array does not mean the name is
    hidden: most post-GDPR records redact only contact fields (email, phone,
    address) while leaving the registrant name/organisation in the clear. We
    only treat the name as redacted when a redaction entry's label or JSONPath
    targets the registrant's name/organisation.
    """
    for entry in doc.get("redacted") or []:
        if not isinstance(entry, dict):
            continue
        parts: list[str] = []
        name = entry.get("name")
        if isinstance(name, dict):
            parts.append(str(name.get("type", "")))
            parts.append(str(name.get("description", "")))
        for key in ("prePath", "postPath", "replacementPath"):
            path = entry.get(key)
            if isinstance(path, str):
                parts.append(path)
        blob = " ".join(parts).lower()
        if "registrant" not in blob:
            continue
        if any(tok in blob for tok in ("name", "organization", "organisation", "'fn'", '"fn"')):
            return True
    return False


def _registrant(doc: dict[str, Any]) -> tuple[str | None, bool]:
    """Return (registrant_name, privacy_protected).

    Post-GDPR most gTLD registrants are redacted: the entity is either absent,
    flagged via RFC 9537 `redacted` for the name specifically, or carries a
    placeholder name. In all those cases we surface ``None`` +
    ``privacy_protected=True``. A ``redacted`` array that only hides contact
    fields (email/phone) leaves a public registrant name intact.
    """
    name_redacted = _registrant_name_redacted(doc)
    entity: dict[str, Any] | None = None
    for ent in _iter_entities(doc):
        if "registrant" in (ent.get("roles") or []):
            entity = ent
            break

    if entity is None:
        return None, True

    name = _vcard_fn(entity)
    if not name or name_redacted or _looks_redacted(name):
        return None, True
    return name, False
