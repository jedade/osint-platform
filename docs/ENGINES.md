# OSINT Engines — Catalogue & Contribution Guide

This is the authoritative living doc for engines shipped in OSINTIA. The
runtime catalogue (visible at `/framework` in the SPA) is built from the
SDK at app boot — this file mirrors what users see there, plus the
contribution process.

The **single source of truth** for engine metadata is the engine class
itself, in `libs/osint-common/osint_common/engines/<family>/<slug>/`.
Everything in the SPA and this file is derived from that.

---

## Current catalogue

### Family: `recon` — Reconnaissance passive

| Engine slug | Tools | Targets | Description |
|---|---|---|---|
| `dns` | `cloudflare_doh`, `google_doh` | domain | DNS records (A/AAAA/MX/NS/TXT/CNAME/SOA) via DoH, multi-resolver concordance, TXT parsing (SPF/DKIM/DMARC/MTA-STS) |
| `subdomains` | `crtsh`, `certspotter`, `wayback`, `alienvault_otx` | domain | Multi-source subdomain enumeration : 2 CT-log operators (Sectigo + SSLMate) + Wayback Machine archive + AlienVault passive-DNS. Concordance ≥ 2 sources = high confidence. |
| `whois` | `rdap` | domain | Passive registration data via RDAP (the JSON successor to port-43 WHOIS), queried through the registry-agnostic redirector rdap.org : registrar, registrant (if public), creation/expiration/update dates, nameservers, domain status codes. Handles domain-not-found, server-down and privacy-redacted cases as structured "unavailable" results. |

Families declared but engineless (roadmap):
- `socmint` — public social networks
- `imint_geoint` — satellite imagery + geolocation
- `sigint` — public signals (BGP, CT certs)
- `cti` — IoC feeds, leak monitoring, blocklists

---

## Standardized integration — what wires up automatically

When a new engine class lands in `osint_common/engines/`, the seed_engines
auto-discovery makes it appear in **3 layers without any extra code**:

- ✅ **Framework catalogue page** (`/framework`) — populated from `families` + `engines` tables
- ✅ **LaunchScan form** — listed when the target type is compatible
- ✅ **Scan execution** — runner picks it up from the registry

The other 3 places where engine output is rendered need a **tiny per-engine
registration** (one function or one component each):

| Layer | Required addition per new engine | Effect if skipped |
|---|---|---|
| `osint_orchestrator/domain/llm_context_builder.py` `_ENGINE_OUTPUT_WHITELIST` | Add the engine's output fields | LLM ignores the engine's output (silent strip — security boundary) |
| `osint_orchestrator/domain/assets.py` `_ENGINE_HANDLERS` | Add `_handle_<slug>(derived, output)` function | Inventory + Graph + TargetDetail skip the engine's assets |
| `frontend/src/features/scan/EngineResults.tsx` | Add `<MyEngineView output={...} />` + switch arm | Falls back to generic JSON viewer (functional but ugly) |

**That's the whole standard.** No DTO change, no API change, no migration
required for any of these. The 3 SPA pages consume the same
`TargetAssetsDTO` shape and pick up new asset categories automatically
once the backend handler is in place.

### Concrete example: `recon.subdomains` integration

When `subdomains` was added, the integration was:

1. **SDK** (engine + tools) — `engines/recon/subdomains/`
2. **Whitelist** — 1 entry added to `_ENGINE_OUTPUT_WHITELIST`
3. **Asset handler** — `_handle_subdomains()` + `subdomains` field on `DerivedAssets`
4. **View component** — `SubdomainsView` in `EngineResults.tsx`

Inventory / Graph / TargetDetail picked up subdomains automatically — they
just iterate `assets.subdomains[]` like they iterate the other categories.

---

## How to add a new engine

The whole flow takes ~10 minutes for a single-tool passive engine. The
seed script auto-discovers the class on next boot; the SPA framework page
displays it from the DB.

### 1. Create the package

```
libs/osint-common/osint_common/engines/<family>/<slug>/
├── __init__.py        # re-exports the Engine class
├── engine.py          # SubdomainsEngine, DnsEngine, … (must satisfy the Engine protocol)
├── schema.py          # pydantic BaseModel for normalised output
└── tools/
    ├── __init__.py
    └── <tool>.py      # each upstream source (one class per file)
```

### 2. Implement the Engine class

Required ClassVars (the auto-discovery uses these to identify your class):
- `family: str` — must be an existing family slug or a new one
- `slug: str` — unique within the family
- `name: str` — human display name
- `description: str` — one-paragraph summary
- `version: str` — semver
- `target_types: frozenset[TargetType]` — what your engine accepts
- `output_schema: type[BaseModel]` — your pydantic shape
- `tools: tuple[type[Tool], ...]` — at least one
- `requires_at_least: int` — minimum successful tools to call `normalize()`
- `timeout_seconds: float`

Plus one async method: `normalize(tool_results, target) -> EngineOutput`.

### 3. Implement each Tool

Required ClassVars:
- `slug`, `name`, `publisher`, `allowed_hosts`, `passive`, `free`,
  `rate_limit_key`, `target_types`

**Optional** but strongly recommended for the OSINT Framework UI:
- `description: str` — what the tool actually does
- `homepage_url: str | None` — docs / vendor page
- `repository_url: str | None` — GitHub / GitLab (None for SaaS APIs)
- `license: str` — license or "Service X (gratuit, sans clé)"
- `maintenance_status: str` — `active` | `maintenance` | `deprecated`
- `last_update: str` — ISO date

One async method: `fetch(target, ctx) -> ToolResult`.

### 4. Whitelist the engine output for the LLM

Add your engine slug + the fields you want sent to the LLM in
`services/osint-orchestrator/osint_orchestrator/domain/llm_context_builder.py`:

```python
_ENGINE_OUTPUT_WHITELIST: dict[str, set[str]] = {
    "dns": {...},
    "<your_slug>": {"target", "<your_field_1>", ...},  # ← add this
}
```

This is the **security boundary**: anything not in the whitelist NEVER
reaches the LLM provider (no PII leakage, no raw blobs).

### 5. (Optional) Add knowledge YAML for citations

If your engine's signals map to well-known standards, drop a YAML in
`services/osint-orchestrator/osint_orchestrator/knowledge/<topic>.yaml`
so the rapport IA and fallback report can cite RFC/NIST/OWASP refs
inline. See `dmarc.yaml` for the shape.

### 6. Reseed + restart

```bash
make migrate    # runs seed_engines.py — auto-discovers your new engine
make up
```

The framework page `/framework` will now show your engine. The LaunchScan
form will offer it for compatible target types. Done.

---

## Architecture invariants

1. **Engines never contact the target.** Hard rule. Tools query
   intermediary CT logs, DoH resolvers, public APIs. Never the target
   itself.
2. **Tools declare `allowed_hosts`** — a frozenset. The runner refuses
   any HTTP call outside this list, and the linter enforces that
   `allowed_hosts` doesn't contain the target's FQDN.
3. **All tools `free=True` + `passive=True`** for any engine surfaced in
   the public catalogue. Paid tools may exist later behind a tenant flag.
4. **Output goes through Pydantic** (`output_schema`) so the schema is
   self-documenting (exported as JSON Schema in the OSINT Framework UI).
5. **Per-finding attribution** (`per_tool_attribution`) is what powers
   the deterministic confidence tier (≥ 2 concordant tools = high) —
   downstream from the engine, not the engine's job to score.

---

## Where the metadata flows

```
Engine + Tool classes (SDK)
        ↓ pkgutil.walk_packages on import
seed_engines.py reads ClassVars
        ↓ INSERT/UPDATE
engines + families tables (PostgreSQL)
        ↓ GET /api/v1/engines + /families
SPA Framework page                    ←  THIS doc
```

Updating this doc when you ship a new engine: just edit the catalogue
table at the top. The architecture invariants below rarely change.
