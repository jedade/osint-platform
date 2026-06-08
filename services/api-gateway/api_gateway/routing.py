"""Static routing table: path pattern → (backend URL, requires_auth).

Path patterns may contain `{seg}` placeholders which match exactly one URL
segment (no slashes). The matcher prefers more specific rules: literal-segment
count is the primary sort key, then placeholder count, then string length.

This is critical for cases like:
    /api/v1/orgs                     → IAM
    /api/v1/orgs/{org_id}/targets    → ORCHESTRATOR

A plain longest-string-prefix matcher would let the IAM rule swallow
everything under /orgs, so the orchestrator routes would never fire.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RouteRule:
    pattern: str              # human-readable pattern, with `{seg}` placeholders
    backend_url: str          # full base URL of the backend service
    requires_auth: bool
    rewrite_prefix: str = ""  # if set, replace `pattern` literal prefix with this

    # Precomputed at construction by `_r` — kept out of __init__ for cleanliness.
    @property
    def prefix(self) -> str:
        """Legacy alias used by callers/tests."""
        return self.pattern


def _r(pattern: str, backend: str, requires_auth: bool) -> RouteRule:
    return RouteRule(pattern=pattern, backend_url=backend, requires_auth=requires_auth)


AUTH = "http://auth-service:8000"
IAM = "http://iam-service:8000"
ORCH = "http://osint-orchestrator:8000"


ROUTES: tuple[RouteRule, ...] = (
    # Auth — public flows (no JWT)
    _r("/api/v1/auth/register",                       AUTH, False),
    _r("/api/v1/auth/verify-email",                   AUTH, False),
    _r("/api/v1/auth/login",                          AUTH, False),
    _r("/api/v1/auth/mfa/verify",                     AUTH, False),
    _r("/api/v1/auth/refresh",                        AUTH, False),
    _r("/api/v1/auth/oauth/",                         AUTH, False),
    _r("/api/v1/auth/password/reset/request",         AUTH, False),
    _r("/api/v1/auth/password/reset/confirm",         AUTH, False),
    # Auth — requires JWT
    _r("/api/v1/auth/logout",                         AUTH, True),
    _r("/api/v1/auth/logout-all",                     AUTH, True),
    # Orchestrator — engine catalogue + scans + targets + inventory + scores
    # Note: sub-paths like /scans/{id}/report or /targets/{id}/assets are
    # matched by the parent /scans or /targets rules via prefix matching,
    # so they don't need their own line. Inventory and org-level scores
    # don't share a prefix with anything existing — they DO need their own.
    _r("/api/v1/families",                            ORCH, True),
    _r("/api/v1/engines",                             ORCH, True),
    _r("/api/v1/orgs/{org_id}/targets",               ORCH, True),
    _r("/api/v1/orgs/{org_id}/scans",                 ORCH, True),
    _r("/api/v1/orgs/{org_id}/inventory",             ORCH, True),
    _r("/api/v1/orgs/{org_id}/scores",                ORCH, True),
    _r("/api/v1/orgs/{org_id}/assistant",             ORCH, True),
    # IAM — all require JWT
    _r("/api/v1/users",                               IAM,  True),
    _r("/api/v1/orgs",                                IAM,  True),
    _r("/api/v1/invitations",                         IAM,  True),
    _r("/api/v1/permissions",                         IAM,  True),
    # Audit logs live under /orgs/{id}/audit — explicit rule because the
    # /orgs/{org_id}/<sub> prefix matcher above only covers `targets`,
    # `scans`, `inventory`, `scores`, `assistant`. /audit needs its own
    # forward to iam-service, which owns the audit_logs table.
    _r("/api/v1/orgs/{org_id}/audit",                 IAM,  True),
)


def _compile_pattern(pattern: str) -> re.Pattern[str]:
    # Replace each {seg} placeholder with [^/]+ so it matches exactly one
    # segment. Anchor at the start, allow either the exact pattern or any
    # sub-path under it ("/foo" matches "/foo" and "/foo/bar").
    parts = pattern.split("/")
    compiled = []
    for p in parts:
        if p.startswith("{") and p.endswith("}"):
            compiled.append("[^/]+")
        else:
            compiled.append(re.escape(p))
    body = "/".join(compiled)
    return re.compile("^" + body + "(/.*)?$")


# Precompile + score every rule once at import (zero cost per request).
_COMPILED: list[tuple[RouteRule, re.Pattern[str], int, int, int]] = []
for _rule in ROUTES:
    _segs = [s for s in _rule.pattern.split("/") if s]
    _literal = sum(1 for s in _segs if not (s.startswith("{") and s.endswith("}")))
    _placeholders = len(_segs) - _literal
    _COMPILED.append(
        (_rule, _compile_pattern(_rule.pattern), _literal, _placeholders, len(_rule.pattern))
    )


def match(path: str) -> RouteRule | None:
    """Return the most specific RouteRule whose pattern matches `path`.

    Specificity ordering:
      1. More literal segments wins.
      2. Tie-break: more placeholder segments wins (longer total path).
      3. Tie-break: longer raw pattern string.
    """
    matches = [
        (rule, lit, plc, length)
        for rule, pat, lit, plc, length in _COMPILED
        if pat.match(path)
    ]
    if not matches:
        return None
    matches.sort(key=lambda t: (t[1], t[2], t[3]), reverse=True)
    return matches[0][0]
