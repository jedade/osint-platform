"""Chat endpoints — converse with the LLM about one specific scan."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from osint_common.authz import assert_org_member, assert_permission
from osint_common.errors import NotFoundError
from osint_common.llm.base import LLMError

from osint_orchestrator.deps import (
    AuthCtxDep,
    LLMRouterDep,
    PolicyCompliantCtxDep,
    RedisDep,
    get_chat_messages_repo,
    get_scan_runs_repo,
    get_scans_repo,
    get_targets_repo,
)
from osint_orchestrator.domain.chat_service import ChatService
from osint_orchestrator.dtos.chat import (
    ChatMessageDTO,
    ChatSendRequest,
    ChatSendResponse,
)
from osint_orchestrator.repositories.chat_messages import ChatMessageRepository
from osint_orchestrator.repositories.scan_runs import ScanRunRepository
from osint_orchestrator.repositories.scans import ScanRepository
from osint_orchestrator.repositories.targets import TargetRepository

router = APIRouter(prefix="/api/v1/orgs/{org_id}/scans/{scan_id}/chat", tags=["Chat"])


@router.get(
    "",
    response_model=list[ChatMessageDTO],
    summary="List chat messages for this scan",
)
async def list_messages(
    org_id: UUID,
    scan_id: UUID,
    ctx: AuthCtxDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    repo: Annotated[ChatMessageRepository, Depends(get_chat_messages_repo)],
) -> list[ChatMessageDTO]:
    assert_org_member(ctx, org_id)
    scan = await scans_repo.get(scan_id, org_id=org_id)
    if scan is None:
        raise NotFoundError("scan")
    rows = await repo.list_for_scan(scan_id)
    return [ChatMessageDTO.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=ChatSendResponse,
    summary="Send a message and get the AI reply",
)
async def send_message(
    org_id: UUID,
    scan_id: UUID,
    payload: ChatSendRequest,
    request: Request,
    ctx: PolicyCompliantCtxDep,
    router_llm: LLMRouterDep,
    redis: RedisDep,
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
    runs_repo: Annotated[ScanRunRepository, Depends(get_scan_runs_repo)],
    targets_repo: Annotated[TargetRepository, Depends(get_targets_repo)],
    repo: Annotated[ChatMessageRepository, Depends(get_chat_messages_repo)],
) -> ChatSendResponse:
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "scans:create")  # same gate as launching a scan
    scan = await scans_repo.get(scan_id, org_id=org_id)
    if scan is None:
        raise NotFoundError("scan")
    target = await targets_repo.get(scan.target_id, org_id=org_id)
    if target is None:
        raise NotFoundError("target")
    runs = await runs_repo.list_for_scan(scan_id)

    service = ChatService(router=router_llm, repo=repo)
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as http:
            user_row, assistant_row = await service.send(
                target=target,
                scan=scan,
                runs=runs,
                user_id=ctx.user_id,
                org_id=org_id,
                message=payload.message,
                http=http,
                redis=redis,
            )
    except LLMError as e:
        # Roll back the user message we may have inserted — keep the chat clean.
        await request.state.db.rollback()
        raise HTTPException(status_code=502, detail=f"LLM unavailable: {e}") from e
    await request.state.db.commit()
    return ChatSendResponse(
        user_message=ChatMessageDTO.model_validate(user_row),
        assistant_message=ChatMessageDTO.model_validate(assistant_row),
    )
