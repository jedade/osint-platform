"""OpenTelemetry bootstrap: traces export to OTLP (Jaeger / Tempo / Honeycomb)."""

from __future__ import annotations

import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def setup_telemetry(
    service_name: str,
    *,
    endpoint: str | None = None,
    sample_ratio: float | None = None,
) -> None:
    """Configure tracing. Idempotent — safe to call once at startup.

    Args:
        service_name: stable identifier (e.g. "auth-service").
        endpoint: OTLP gRPC endpoint; defaults to OTEL_EXPORTER_OTLP_ENDPOINT.
        sample_ratio: 0.0..1.0; defaults to OTEL_TRACES_SAMPLER_ARG.
    """
    endpoint = endpoint or os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")

    resource = Resource.create(
        {
            "service.name": service_name,
            "service.namespace": "osint-platform",
            "deployment.environment": os.getenv("ENV", "dev"),
        }
    )

    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
    )
    trace.set_tracer_provider(provider)
