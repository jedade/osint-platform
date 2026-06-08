"""Structlog configuration shared by all services.

Output: JSON in production / staging, key-value (human) in dev.
Always:
- Adds timestamp (UTC, ISO8601).
- Adds log level.
- Adds the `service` field (from env).
- Runs the PII scrubber LAST so nothing slips through.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

import structlog

from osint_common.logging.scrubber import scrub_event


def configure_logging(
    *,
    service_name: str,
    level: str = "INFO",
    json_output: bool | None = None,
) -> None:
    """Configure structlog + stdlib logging. Call once at service startup."""
    if json_output is None:
        json_output = os.getenv("ENV", "dev") != "dev"

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level.upper(),
    )

    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _add_service(service_name),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        scrub_event,  # MUST be last — protect anything added above
    ]
    if json_output:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer(colors=True))

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        cache_logger_on_first_use=True,
    )


def _add_service(name: str) -> Any:
    def processor(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
        event_dict.setdefault("service", name)
        return event_dict

    return processor


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name) if name else structlog.get_logger()
