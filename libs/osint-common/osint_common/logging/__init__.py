"""Structured logging with automatic PII scrubbing.

All services use this — never call the stdlib `logging` module directly outside
of bootstrap code.

Refs:
- ASVS V16.3: log content must NOT include secrets, full PAN, passwords, full
  emails, full session tokens, etc.
"""

from osint_common.logging.scrubber import (
    PII_PATTERNS,
    mask_email,
    scrub_event,
)
from osint_common.logging.setup import configure_logging, get_logger

__all__ = [
    "PII_PATTERNS",
    "configure_logging",
    "get_logger",
    "mask_email",
    "scrub_event",
]
