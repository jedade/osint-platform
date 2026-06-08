"""FastAPI dependencies — repositories, settings, auth context, policy gate."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from osint_common.auth.context import AAL, AuthContext
from osint_common.llm.router import LLMRouter

from osint_orchestrator.config import Settings, get_settings
from osint_orchestrator.db.session import get_session
from osint_orchestrator.repositories.chat_messages import ChatMessageRepository
from osint_orchestrator.repositories.engines import EngineRepository, FamilyRepository
from osint_orchestrator.repositories.findings import FindingRepository
from osint_orchestrator.repositories.raw_blobs import RawBlobRepository
from osint_orchestrator.repositories.reports import ReportRepository
from osint_orchestrator.repositories.scan_runs import ScanRunRepository
from osint_orchestrator.repositories.scan_scores import ScanScoreRepository
from osint_orchestrator.repositories.scans import ScanRepository
from osint_orchestrator.repositories.targets import TargetRepository


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------------------------------------------------------------------------
# Infra deps
# ---------------------------------------------------------------------------
def get_redis(request: Request) -> Redis:
    return request.app.state.redis


RedisDep = Annotated[Redis, Depends(get_redis)]


def get_llm_router(request: Request) -> LLMRouter:
    return request.app.state.llm_router


LLMRouterDep = Annotated[LLMRouter, Depends(get_llm_router)]


# ---------------------------------------------------------------------------
# Repositories
# ---------------------------------------------------------------------------
def get_families_repo(s: SessionDep) -> FamilyRepository:
    return FamilyRepository(s)


def get_engines_repo(s: SessionDep) -> EngineRepository:
    return EngineRepository(s)


def get_targets_repo(s: SessionDep) -> TargetRepository:
    return TargetRepository(s)


def get_scans_repo(s: SessionDep) -> ScanRepository:
    return ScanRepository(s)


def get_scan_runs_repo(s: SessionDep) -> ScanRunRepository:
    return ScanRunRepository(s)


def get_raw_blobs_repo(s: SessionDep) -> RawBlobRepository:
    return RawBlobRepository(s)


def get_findings_repo(s: SessionDep) -> FindingRepository:
    return FindingRepository(s)


def get_reports_repo(s: SessionDep) -> ReportRepository:
    return ReportRepository(s)


def get_chat_messages_repo(s: SessionDep) -> ChatMessageRepository:
    return ChatMessageRepository(s)


def get_scan_scores_repo(s: SessionDep) -> ScanScoreRepository:
    return ScanScoreRepository(s)


# ---------------------------------------------------------------------------
# Auth context — built from trusted headers set by api-gateway. Same shape
# as iam-service so future cross-service consistency stays free.
# ---------------------------------------------------------------------------
async def auth_context(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    x_user_email: Annotated[str | None, Header(alias="X-User-Email")] = None,
    x_is_platform_admin: Annotated[str, Header(alias="X-Platform-Admin")] = "false",
    x_active_org_id: Annotated[str | None, Header(alias="X-Active-Org-Id")] = None,
    x_org_role: Annotated[str | None, Header(alias="X-Org-Role")] = None,
    x_permissions: Annotated[str | None, Header(alias="X-Permissions")] = None,
    x_aal: Annotated[str, Header(alias="X-AAL")] = "AAL1",
    x_session_id: Annotated[str | None, Header(alias="X-Session-Id")] = None,
    x_jti: Annotated[str | None, Header(alias="X-Jti")] = None,
    x_issued_at: Annotated[str | None, Header(alias="X-Issued-At")] = None,
    x_expires_at: Annotated[str | None, Header(alias="X-Expires-At")] = None,
) -> AuthContext:
    if not x_user_id or not x_user_email or not x_session_id or not x_jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing auth headers")

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    issued_at = (
        datetime.fromtimestamp(int(x_issued_at), tz=timezone.utc)
        if x_issued_at else now
    )
    expires_at = (
        datetime.fromtimestamp(int(x_expires_at), tz=timezone.utc)
        if x_expires_at else now
    )
    return AuthContext(
        user_id=UUID(x_user_id),
        email=x_user_email,
        email_verified=True,
        is_platform_admin=x_is_platform_admin.lower() == "true",
        active_org_id=UUID(x_active_org_id) if x_active_org_id else None,
        org_role=x_org_role,
        permissions=frozenset((x_permissions or "").split(",")) - {""},
        aal=AAL(x_aal),
        session_id=UUID(x_session_id),
        jti=UUID(x_jti),
        issued_at=issued_at,
        expires_at=expires_at,
        last_full_auth_at=issued_at,
    )


AuthCtxDep = Annotated[AuthContext, Depends(auth_context)]


# ---------------------------------------------------------------------------
# Policy gate — the orchestrator MUST refuse scans/targets if the org hasn't
# signed the current charter. Since we don't have direct DB access to iam_db,
# we trust the gateway's `X-Policy-Signed` claim (forwarded after refresh).
# Until that's wired, we fall through (logged) — see TODO.
# ---------------------------------------------------------------------------
async def require_policy_signed_orchestrator(
    ctx: AuthCtxDep,
    x_policy_signed: Annotated[str, Header(alias="X-Policy-Signed")] = "true",
) -> AuthContext:
    if ctx.is_platform_admin:
        return ctx
    if x_policy_signed.lower() not in ("true", "1", "yes"):
        from osint_common.errors import PolicySignatureRequiredError
        raise PolicySignatureRequiredError(needs_resign=False)
    return ctx


PolicyCompliantCtxDep = Annotated[AuthContext, Depends(require_policy_signed_orchestrator)]
