"""Observability: OpenTelemetry traces + Prometheus metrics.

Every service calls `setup_telemetry(service_name)` at startup. After that:
- HTTP requests, DB queries, Redis ops and outbound HTTP are auto-instrumented.
- Custom spans: `with tracer.start_as_current_span("name"): ...`
- Metrics counters/histograms: see `metrics.py`.
"""

from osint_common.telemetry.metrics import (
    REQUEST_DURATION,
    REQUESTS_TOTAL,
    SECURITY_EVENTS_TOTAL,
    metrics_endpoint,
)
from osint_common.telemetry.setup import setup_telemetry

__all__ = [
    "REQUESTS_TOTAL",
    "REQUEST_DURATION",
    "SECURITY_EVENTS_TOTAL",
    "metrics_endpoint",
    "setup_telemetry",
]
