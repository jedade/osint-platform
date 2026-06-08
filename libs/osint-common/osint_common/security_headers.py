"""HTTP security headers — applied by every service as defense in depth (ASVS V14.4).

Caddy also injects most of these at the proxy layer, but applying them at the
application layer too means we are still safe if the proxy is bypassed (e.g.,
direct in-cluster traffic, future migration off Caddy, debug exposure).

CSP notes:
- `'unsafe-inline'` is permitted ONLY for styles because Swagger UI / Redoc
  require inline `<style>` tags. We do not allow inline scripts.
- `cdn.jsdelivr.net` is allowed in `script-src` and `style-src` because the
  bundled API docs UIs (Scalar at /api/scalar, Swagger UI at /api/docs, Redoc
  at /api/redoc) load their bundles from that CDN. If you self-host the bundles
  later, drop those allowances and tighten back to `'self'`.
- Tighten `connect-src` if you embed external APIs in the docs UIs.
"""

from __future__ import annotations

SECURITY_HEADERS: dict[str, str] = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "img-src 'self' data: https:; "
        "font-src 'self' data: https://cdn.jsdelivr.net; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "object-src 'none'"
    ),
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": (
        "geolocation=(), microphone=(), camera=(), payment=(), usb=(), "
        "magnetometer=(), gyroscope=(), accelerometer=()"
    ),
    "Cross-Origin-Embedder-Policy": "require-corp",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    # Belt and braces for legacy clients
    "X-XSS-Protection": "0",
}


def apply_to_response(headers: dict[str, str]) -> None:
    """Merge SECURITY_HEADERS into a mutable headers mapping (won't overwrite existing)."""
    for k, v in SECURITY_HEADERS.items():
        headers.setdefault(k, v)
