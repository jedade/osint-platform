"""Shared auth types used across services.

`AuthContext` is the canonical "who is calling and what can they do" object,
extracted from a validated JWT by the api-gateway and propagated to downstream
services through trusted headers (after HMAC verification).
"""

from osint_common.auth.context import AAL, AuthContext, JWTClaims

__all__ = ["AAL", "AuthContext", "JWTClaims"]
