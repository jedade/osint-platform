"""Web search — fetches a handful of authoritative results for a topic.

Used by ReportService/ChatService to fetch up-to-date references from the
public web (RFCs, vendor docs, CERT advisories) and feed them to the LLM
as `[^web_N]` citations.

Security model
--------------
- **Strict allowlist of domains**. The LLM cannot inject arbitrary URLs into
  the citation set — only entries whose URL host is in `ALLOWED_HOSTS` get
  through. This is anti-SSRF + anti-LLM-hallucination.
- **No body scraping**. We only return the title/snippet that DuckDuckGo's
  HTML endpoint already returns. Body fetch would expand attack surface
  (parsing remote HTML) for marginal benefit.
- **Redis cache** with 24h TTL. DDG rate-limits aggressively; repeated
  scans on the same topic share the cached result.
- **Rate limit per org**: 30 searches / hour, enforced via Redis SETEX
  counter. Beyond that the function returns an empty list — never raises,
  the LLM just gets no extra refs.

Rate limit chose for safety: 30/hour means a single org can't accidentally
DoS DDG and get the platform IP banned.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlparse

import httpx
import structlog
from redis.asyncio import Redis

logger = structlog.get_logger(__name__)


# ---- Allowlist — only these domains can show up in the LLM citation set ----
# Sorted by category for readability. Add new entries via PR after vetting.
ALLOWED_HOSTS: frozenset[str] = frozenset({
    # IETF / IANA — protocol standards
    "datatracker.ietf.org",
    "www.rfc-editor.org",
    "www.iana.org",
    # NIST — security standards
    "csrc.nist.gov",
    "nvd.nist.gov",
    "www.nist.gov",
    # MITRE — CVEs and ATT&CK
    "cve.mitre.org",
    "www.cve.org",
    "attack.mitre.org",
    # OWASP
    "owasp.org",
    "cheatsheetseries.owasp.org",
    # ENISA / ANSSI / CISA — national / EU CERTs
    "www.enisa.europa.eu",
    "www.ssi.gouv.fr",
    "cyber.gouv.fr",
    "www.cisa.gov",
    # CA/Browser Forum
    "cabforum.org",
    # Major vendor docs (mail/DNS-relevant)
    "support.google.com",
    "learn.microsoft.com",
    "docs.cloudflare.com",
    "www.cloudflare.com",
    # MAAWG / DMARC-specific
    "www.m3aawg.org",
    "dmarc.org",
})

_RATE_LIMIT_PER_HOUR = 30
_CACHE_TTL_SECONDS = 24 * 3600
_DDG_TIMEOUT = 8.0
_DDG_HTML_URL = "https://html.duckduckgo.com/html/"


@dataclass(slots=True)
class WebRef:
    title: str
    url: str
    snippet: str
    host: str


def _is_allowed(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    if not host:
        return False
    if host in ALLOWED_HOSTS:
        return True
    # Allow exact-match subdomains of allowed hosts (e.g. docs.X under X).
    # We do NOT allow arbitrary subdomains of foo.com just because foo.com is
    # in the list — that's a hijack waiting to happen. Stick to exact match.
    return False


def _cache_key(query: str) -> str:
    digest = hashlib.sha256(query.strip().lower().encode("utf-8")).hexdigest()[:16]
    return f"web_search:cache:{digest}"


def _rate_key(org_id: str) -> str:
    return f"web_search:rate:{org_id}"


async def _check_rate_limit(redis: Redis, org_id: str) -> bool:
    """Atomic INCR + EXPIRE; returns False (i.e. blocked) when over budget."""
    key = _rate_key(org_id)
    pipe = redis.pipeline()
    pipe.incr(key, 1)
    pipe.expire(key, 3600)
    count, _ = await pipe.execute()
    return int(count) <= _RATE_LIMIT_PER_HOUR


async def web_search(
    *,
    query: str,
    org_id: str,
    http: httpx.AsyncClient,
    redis: Redis,
    max_results: int = 4,
) -> list[WebRef]:
    """Return at most `max_results` allowlisted refs for `query`.

    Failure modes are SILENT: returns []. The LLM can always produce a
    report without external refs — we never want a transient DDG outage
    to break the pipeline.
    """
    query = (query or "").strip()
    if not query or len(query) > 256:
        return []

    # 1. Cache hit?
    cached = await _safe_redis(redis.get(_cache_key(query)))
    if cached:
        try:
            return [WebRef(**r) for r in json.loads(cached)]
        except (json.JSONDecodeError, TypeError):
            pass  # corrupted cache — fall through

    # 2. Rate-limit check
    allowed = await _safe_redis(_check_rate_limit(redis, org_id), default=True)
    if not allowed:
        logger.info("web_search_rate_limited", org_id=org_id)
        return []

    # 3. Fetch from DDG (HTML endpoint, no API key needed)
    try:
        resp = await http.post(
            _DDG_HTML_URL,
            data={"q": query, "kl": "wt-wt"},  # 'wt-wt' = no region bias
            headers={
                "User-Agent": "Mozilla/5.0 (OSINTIA defensive research)",
                "Accept": "text/html",
            },
            timeout=_DDG_TIMEOUT,
        )
        if resp.status_code != 200:
            logger.warning("web_search_ddg_status", status=resp.status_code)
            return []
        html = resp.text
    except (httpx.HTTPError, asyncio.TimeoutError) as e:
        logger.warning("web_search_ddg_error", error=str(e))
        return []

    # 4. Parse — minimal regex, NO BeautifulSoup (keeps deps lean).
    refs = _parse_ddg_html(html, max_allowed=max_results)

    # 5. Cache regardless of result count (negative cache is fine)
    payload = json.dumps([asdict(r) for r in refs])
    await _safe_redis(redis.setex(_cache_key(query), _CACHE_TTL_SECONDS, payload))
    return refs


# ---- HTML parsing — minimal, regex-based ----------------------------------
import re

# DDG HTML result block:
#   <a rel="nofollow" class="result__a" href="HREF">TITLE</a>
#   ... <a class="result__snippet" ...>SNIPPET</a>
_RESULT_RE = re.compile(
    r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>'
    r'.*?<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
    re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


def _strip_html(s: str) -> str:
    return _WHITESPACE_RE.sub(" ", _TAG_RE.sub("", s)).strip()


def _unwrap_ddg_redirect(href: str) -> str:
    """DDG wraps result URLs in `//duckduckgo.com/l/?uddg=ENCODED&...`.

    We extract the `uddg` param so the final allowlist check is on the real
    destination, not on duckduckgo.com.
    """
    from urllib.parse import parse_qs, urlparse, unquote
    if href.startswith("//"):
        href = "https:" + href
    if "duckduckgo.com/l/" in href:
        try:
            qs = parse_qs(urlparse(href).query)
            target = qs.get("uddg", [None])[0]
            if target:
                return unquote(target)
        except Exception:  # noqa: BLE001
            return href
    return href


def _parse_ddg_html(html: str, *, max_allowed: int) -> list[WebRef]:
    refs: list[WebRef] = []
    for raw_href, title_html, snippet_html in _RESULT_RE.findall(html):
        href = _unwrap_ddg_redirect(raw_href.strip())
        if not _is_allowed(href):
            continue
        title = _strip_html(title_html)
        snippet = _strip_html(snippet_html)
        host = (urlparse(href).hostname or "").lower()
        refs.append(WebRef(title=title, url=href, snippet=snippet, host=host))
        if len(refs) >= max_allowed:
            break
    return refs


# ---- Resilient Redis wrapper — never raises ------------------------------
async def _safe_redis(awaitable, *, default=None):
    try:
        return await awaitable
    except Exception:  # noqa: BLE001 — Redis is best-effort, never block
        return default
