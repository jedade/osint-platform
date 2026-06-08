"""OAuth endpoints (Google, Microsoft, GitHub).

Phase 2 ships the STRUCTURE — PKCE, state, nonce, callback wiring. The
provider-specific exchange logic is stubbed in `oauth_providers.py` and
returns 501 until Phase 2.5 wires Authlib for each provider.

When implemented, each provider call MUST:
- Use PKCE (S256, 43-128 char verifier).
- Validate `state` (timing-safe, single-use, 5 min TTL).
- Validate ID-token `iss`, `aud`, `nonce`, signature against provider JWKS.
- REQUIRE `email_verified=true` from the provider.
- Reject linking to an existing account whose email is NOT verified
  (anti-takeover).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status

router = APIRouter(prefix="/auth/oauth", tags=["OAuth"])

_PROVIDERS = frozenset({"google", "microsoft", "github"})


@router.get(
    "/{provider}/start",
    summary="Begin OAuth flow (PKCE + state + nonce). Phase 2.5.",
    description="""
Returns a 302 redirect to the provider's authorize endpoint with:
- `response_type=code`
- `code_challenge` (PKCE, S256)
- `state` (CSRF, 32 bytes, single-use)
- `nonce` (OIDC replay protection)
- `scope` (provider-specific)

**Phase 2 returns 501 — wiring lands in Phase 2.5.**
    """,
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
async def oauth_start(
    provider: Annotated[str, Path(pattern=r"^(google|microsoft|github)$")],
) -> None:
    if provider not in _PROVIDERS:
        raise HTTPException(status_code=404)
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"OAuth provider '{provider}' not yet wired (Phase 2.5)",
    )


@router.get(
    "/{provider}/callback",
    summary="OAuth callback. Phase 2.5.",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
async def oauth_callback(
    provider: Annotated[str, Path(pattern=r"^(google|microsoft|github)$")],
    code: Annotated[str | None, Query(max_length=2048)] = None,
    state: Annotated[str | None, Query(max_length=128)] = None,
    error: Annotated[str | None, Query(max_length=64)] = None,
) -> None:
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"OAuth provider '{provider}' callback not yet wired (Phase 2.5)",
    )
