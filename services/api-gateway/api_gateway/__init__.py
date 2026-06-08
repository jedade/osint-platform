"""OSINT Platform — api-gateway.

Single inbound entry point behind Caddy. Validates JWTs locally against the
JWKS published by auth-service, enforces rate limits, strips client-supplied
trust headers, injects validated identity headers, and forwards to the right
backend service.
"""

__version__ = "0.1.0"
