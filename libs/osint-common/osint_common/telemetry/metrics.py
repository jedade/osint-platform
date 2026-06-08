"""Prometheus metrics shared across services.

Exposed under `/metrics` on each service (internal port only — never via Caddy).
"""

from __future__ import annotations

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Histogram,
    generate_latest,
)

REQUESTS_TOTAL = Counter(
    "osint_http_requests_total",
    "Total HTTP requests",
    labelnames=("service", "method", "route", "status"),
)

REQUEST_DURATION = Histogram(
    "osint_http_request_duration_seconds",
    "HTTP request duration",
    labelnames=("service", "method", "route"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

# Security events: track login failures, rate-limit hits, BOLA attempts.
SECURITY_EVENTS_TOTAL = Counter(
    "osint_security_events_total",
    "Security-relevant events",
    labelnames=("service", "event_type", "outcome"),  # e.g. ("auth", "login", "denied")
)


def metrics_endpoint() -> tuple[bytes, str]:
    """Return (body, content_type) for a `/metrics` handler."""
    return generate_latest(), CONTENT_TYPE_LATEST
