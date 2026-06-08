"""Uniform error hierarchy and response envelope.

All errors raised by services derive from `DomainError`. The FastAPI exception
handler converts them into the canonical envelope:

    {
      "error": {
        "code": "INVALID_CREDENTIALS",
        "message": "Invalid email or password",
        "details": {},
        "request_id": "<uuid>",
        "timestamp": "<iso8601>",
        "docs_url": "https://docs.osint-platform.com/errors/INVALID_CREDENTIALS"
      }
    }

Security notes (ASVS V16):
- Never include stack traces or internal paths in `details`.
- Use the SAME message for "user not found" and "wrong password" (anti-enumeration).
- Return 404 (not 403) for cross-org access attempts (BOLA — API1).
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ErrorCode(StrEnum):
    """Stable error codes — every code MUST have a docs entry."""

    # 400 — Validation
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_INPUT = "INVALID_INPUT"
    WEAK_PASSWORD = "WEAK_PASSWORD"
    BREACHED_PASSWORD = "BREACHED_PASSWORD"

    # 401 — Authentication
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    EMAIL_NOT_VERIFIED = "EMAIL_NOT_VERIFIED"
    INVALID_TOKEN = "INVALID_TOKEN"
    EXPIRED_TOKEN = "EXPIRED_TOKEN"
    REVOKED_TOKEN = "REVOKED_TOKEN"
    MFA_REQUIRED = "MFA_REQUIRED"
    MFA_INVALID = "MFA_INVALID"
    REAUTH_REQUIRED = "REAUTH_REQUIRED"

    # 403 — Authorization
    PERMISSION_DENIED = "PERMISSION_DENIED"
    INSUFFICIENT_AAL = "INSUFFICIENT_AAL"
    POLICY_NOT_SIGNED = "POLICY_NOT_SIGNED"
    POLICY_NEEDS_RESIGN = "POLICY_NEEDS_RESIGN"

    # 404 — Not found (also returned for BOLA to avoid enumeration)
    NOT_FOUND = "NOT_FOUND"

    # 409 — Conflict
    CONFLICT = "CONFLICT"
    EMAIL_ALREADY_USED = "EMAIL_ALREADY_USED"
    ORG_NAME_TAKEN = "ORG_NAME_TAKEN"

    # 422 — Business rule
    BUSINESS_RULE_VIOLATED = "BUSINESS_RULE_VIOLATED"

    # 423 — Account locked
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"

    # 429 — Rate limit
    RATE_LIMITED = "RATE_LIMITED"

    # 503 — Service unavailable
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    DEPENDENCY_FAILURE = "DEPENDENCY_FAILURE"

    # 500 — Internal (last resort; never leak internals)
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ErrorResponse(BaseModel):
    """Canonical HTTP error envelope."""

    code: ErrorCode
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: UUID = Field(default_factory=uuid4)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    docs_url: str | None = None


class DomainError(Exception):
    """Base class for all domain errors raised by services."""

    code: ErrorCode = ErrorCode.INTERNAL_ERROR
    http_status: int = 500
    default_message: str = "Internal error"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details or {}
        super().__init__(self.message)

    def to_response(self, request_id: UUID | None = None) -> ErrorResponse:
        return ErrorResponse(
            code=self.code,
            message=self.message,
            details=self.details,
            request_id=request_id or uuid4(),
            docs_url=f"https://docs.osint-platform.com/errors/{self.code.value}",
        )


# ---------------------------------------------------------------------------
# 400 — Validation
# ---------------------------------------------------------------------------
class ValidationError(DomainError):
    code = ErrorCode.VALIDATION_ERROR
    http_status = 400
    default_message = "Validation failed"


# ---------------------------------------------------------------------------
# 401 — Authentication
# ---------------------------------------------------------------------------
class AuthenticationError(DomainError):
    """Generic authentication failure. Use SAME message for all login failures."""

    code = ErrorCode.INVALID_CREDENTIALS
    http_status = 401
    default_message = "Invalid email or password"


class ReauthRequiredError(DomainError):
    """User must re-authenticate (NIST 800-63B-4 §7.2 — 12h for AAL2)."""

    code = ErrorCode.REAUTH_REQUIRED
    http_status = 401
    default_message = "Re-authentication required for this action"


# ---------------------------------------------------------------------------
# 403 — Authorization
# ---------------------------------------------------------------------------
class PermissionDeniedError(DomainError):
    """User authenticated but lacks the required permission.

    WARNING: for cross-org BOLA attempts, raise NotFoundError instead to avoid
    revealing the existence of the resource (API1 — BOLA).
    """

    code = ErrorCode.PERMISSION_DENIED
    http_status = 403
    default_message = "Permission denied"


class PolicySignatureRequiredError(DomainError):
    """Org must sign (or re-sign) the acceptable-use policy before this action.

    Returned with `error_code=POLICY_NOT_SIGNED` (never-signed) or
    `POLICY_NEEDS_RESIGN` (signed an older version). The SPA listens for these
    codes and forces a redirect to /onboarding/policy.
    """

    http_status = 403
    default_message = "Acceptable-use policy must be signed before this action"

    def __init__(
        self,
        *,
        needs_resign: bool = False,
        current_version: str | None = None,
        signed_version: str | None = None,
    ) -> None:
        self.code = (
            ErrorCode.POLICY_NEEDS_RESIGN if needs_resign else ErrorCode.POLICY_NOT_SIGNED
        )
        details: dict[str, Any] = {}
        if current_version:
            details["current_policy_version"] = current_version
        if signed_version:
            details["signed_policy_version"] = signed_version
        super().__init__(self.default_message, details=details)


# ---------------------------------------------------------------------------
# 404 — Not found
# ---------------------------------------------------------------------------
class NotFoundError(DomainError):
    code = ErrorCode.NOT_FOUND
    http_status = 404
    default_message = "Resource not found"

    def __init__(
        self,
        resource_type: str | None = None,
        resource_id: Any = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        msg = "Resource not found"
        # SECURITY: do NOT include the actual ID in user-facing message to avoid
        # confirming/denying its existence.
        merged: dict[str, Any] = {}
        if resource_type:
            merged["resource_type"] = resource_type
        if details:
            merged.update(details)
        super().__init__(msg, details=merged)


# ---------------------------------------------------------------------------
# 409 — Conflict
# ---------------------------------------------------------------------------
class ConflictError(DomainError):
    code = ErrorCode.CONFLICT
    http_status = 409
    default_message = "Resource conflict"


# ---------------------------------------------------------------------------
# 422 — Business rule
# ---------------------------------------------------------------------------
class BusinessRuleError(DomainError):
    code = ErrorCode.BUSINESS_RULE_VIOLATED
    http_status = 422
    default_message = "Business rule violated"


# ---------------------------------------------------------------------------
# 429 — Rate limit
# ---------------------------------------------------------------------------
class RateLimitError(DomainError):
    code = ErrorCode.RATE_LIMITED
    http_status = 429
    default_message = "Too many requests"

    def __init__(
        self,
        message: str | None = None,
        *,
        retry_after_seconds: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged = dict(details or {})
        if retry_after_seconds is not None:
            merged["retry_after_seconds"] = retry_after_seconds
        super().__init__(message, details=merged)
        self.retry_after_seconds = retry_after_seconds


# ---------------------------------------------------------------------------
# 503 — Service unavailable
# ---------------------------------------------------------------------------
class ServiceUnavailableError(DomainError):
    code = ErrorCode.SERVICE_UNAVAILABLE
    http_status = 503
    default_message = "Service temporarily unavailable"
