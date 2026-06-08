"""Uniform error types and HTTP error response format.

Every service raises one of these errors; FastAPI exception handlers translate
them into the canonical error envelope documented in docs/API.md.
"""

from osint_common.errors.base import (
    AuthenticationError,
    BusinessRuleError,
    ConflictError,
    DomainError,
    ErrorCode,
    ErrorResponse,
    NotFoundError,
    PermissionDeniedError,
    PolicySignatureRequiredError,
    RateLimitError,
    ReauthRequiredError,
    ServiceUnavailableError,
    ValidationError,
)

__all__ = [
    "AuthenticationError",
    "BusinessRuleError",
    "ConflictError",
    "DomainError",
    "ErrorCode",
    "ErrorResponse",
    "NotFoundError",
    "PermissionDeniedError",
    "PolicySignatureRequiredError",
    "RateLimitError",
    "ReauthRequiredError",
    "ServiceUnavailableError",
    "ValidationError",
]
