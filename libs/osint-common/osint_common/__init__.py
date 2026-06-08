"""Shared library for OSINT Platform services.

Provides cross-cutting concerns: errors, auth context, crypto primitives,
HMAC inter-service auth, SSRF protection, validators, pagination, telemetry,
event publishing, logging, security headers, and authz helpers.

No service-specific logic lives here.
"""

__version__ = "0.1.0"
