"""Global Copilot endpoint — defensive OSINT / infra Q&A, no scan context."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from osint_common.authz import assert_org_member
from osint_common.llm.base import LLMError

from osint_orchestrator.deps import AuthCtxDep, LLMRouterDep
from osint_orchestrator.domain.assistant_service import AssistantService

router = APIRouter(prefix="/api/v1/orgs/{org_id}/assistant", tags=["Assistant"])


class AssistantHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content_md: str = Field(..., min_length=1, max_length=4000)


class AssistantAskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(..., min_length=1, max_length=4000)
    # The SPA keeps the conversation in component state and re-sends it on
    # each turn — no DB rows. Capped at 10 by the service.
    history: list[AssistantHistoryItem] = Field(default_factory=list, max_length=20)


class AssistantAskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_md: str
    provider: str
    model: str
    prompt_version: str
    latency_ms: int


@router.post(
    "/ask",
    response_model=AssistantAskResponse,
    summary="Ask the global OSINT/infra assistant",
)
async def ask_assistant(
    org_id: UUID,
    payload: AssistantAskRequest,
    ctx: AuthCtxDep,
    router_llm: LLMRouterDep,
) -> AssistantAskResponse:
    # We require org membership to keep the abuse surface contained — every
    # call burns a free-tier LLM quota share; pinning to a tenant gives us a
    # natural rate-limit boundary if we add throttling later.
    assert_org_member(ctx, org_id)
    service = AssistantService(router=router_llm)
    try:
        reply = await service.ask(
            message=payload.message,
            history=[(h.role, h.content_md) for h in payload.history],
        )
    except LLMError as e:
        raise HTTPException(status_code=502, detail=f"LLM unavailable: {e}") from e
    return AssistantAskResponse(
        content_md=reply.content_md,
        provider=reply.provider,
        model=reply.model,
        prompt_version=reply.prompt_version,
        latency_ms=reply.latency_ms,
    )
