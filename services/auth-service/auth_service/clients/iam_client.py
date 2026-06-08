"""HMAC-signed client to call iam-service's `/internal/iam/resolve-context`.

Used at login / MFA verify / refresh to enrich the JWT we sign with the
user's current org membership, role, and permission set.

Fail-open: if iam-service is unreachable or returns an error, we return an
"empty" `IAMResolvedContext` (no org, no permissions) and log a warning.
The user still gets a valid JWT — they just can't do much until the call
succeeds on next refresh. Refusing login when a downstream is flaky is worse
than degraded access.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import structlog
from pydantic import BaseModel, ConfigDict

from osint_common.hmac import HMACSigner

logger = structlog.get_logger(__name__)


class IAMResolvedOrg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    role_slug: str
    permissions: list[str]


class IAMResolvedContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    email: str
    full_name: str
    is_platform_admin: bool
    status: str
    active_org: IAMResolvedOrg | None = None
    available_orgs: list[UUID] = []

    @classmethod
    def empty(cls, *, user_id: UUID, email: str) -> IAMResolvedContext:
        """Fallback when iam-service is unreachable."""
        return cls(
            user_id=user_id,
            email=email,
            full_name="",
            is_platform_admin=False,
            status="active",
            active_org=None,
            available_orgs=[],
        )


@dataclass(slots=True)
class IAMClient:
    base_url: str
    signer: HMACSigner
    timeout_seconds: float = 3.0
    fail_open: bool = True

    async def resolve_context(
        self,
        *,
        user_id: UUID,
        preferred_org_id: UUID | None = None,
    ) -> IAMResolvedContext:
        path = "/internal/iam/resolve-context"
        body_dict: dict[str, Any] = {"user_id": str(user_id)}
        if preferred_org_id is not None:
            body_dict["preferred_org_id"] = str(preferred_org_id)
        body = json.dumps(body_dict, separators=(",", ":")).encode("utf-8")

        headers = self.signer.sign("POST", path, body).to_dict()
        headers["Content-Type"] = "application/json"

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    self.base_url.rstrip("/") + path,
                    content=body,
                    headers=headers,
                )
                response.raise_for_status()
                return IAMResolvedContext.model_validate(response.json())
        except (httpx.HTTPError, httpx.TimeoutException, ValueError) as e:
            if not self.fail_open:
                raise
            logger.warning(
                "iam_resolve_context_failed_failing_open",
                user_id=str(user_id),
                error=str(e),
                error_type=type(e).__name__,
            )
            return IAMResolvedContext.empty(user_id=user_id, email="")
