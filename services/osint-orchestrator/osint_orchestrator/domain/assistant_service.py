"""Global OSINT assistant — stateless, no scan context.

Powers the bottom-right Copilot FAB. Unlike `ChatService` which is bound to
one scan, this answers any defensive-OSINT / infra-security question with
no persistence (no DB tables, no history beyond the request).

For v1 the conversation is ephemeral: each POST sends the recent messages
inline from the client. We can add server-side history later if usage
patterns demand it — for now keeping the surface minimal avoids a half-baked
feature.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import structlog
from pydantic import BaseModel, ConfigDict, Field

from osint_common.llm.base import LLMError
from osint_common.llm.router import LLMRouter

from osint_orchestrator.domain.prompts import (
    ASSISTANT_PROMPT_VERSION,
    ASSISTANT_SYSTEM,
)

logger = structlog.get_logger(__name__)

# Cap inbound history so a malicious client can't flood the LLM with 100 turns.
_MAX_HISTORY = 10


class AssistantLLMOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    content_md: str = Field(..., min_length=1, max_length=4000)


@dataclass(slots=True)
class AssistantReply:
    content_md: str
    provider: str
    model: str
    prompt_version: str
    latency_ms: int


def _format_history(history: list[tuple[str, str]]) -> str:
    """Render past turns as plain text the LLM can read. Same shape as
    chat_service so the model sees a consistent transcript style."""
    if not history:
        return ""
    lines = ["# Historique récent\n"]
    for role, content in history[-_MAX_HISTORY:]:
        prefix = "Utilisateur" if role == "user" else "OSINTIA"
        lines.append(f"\n## {prefix}\n{content.strip()}\n")
    return "".join(lines)


class AssistantService:
    def __init__(self, router: LLMRouter) -> None:
        self._router = router

    async def ask(
        self,
        *,
        message: str,
        history: list[tuple[str, str]],
    ) -> AssistantReply:
        """history is [(role, content_md), ...] in chronological order."""
        message = message.strip()
        if not message:
            raise ValueError("empty message")
        history_text = _format_history(history)
        user_prompt = f"{history_text}\n# Question de l'utilisateur\n{message}".strip()
        started = time.monotonic()
        try:
            resp = await self._router.chat_structured(
                system=ASSISTANT_SYSTEM,
                user=user_prompt,
                schema=AssistantLLMOutput,
                prompt_version=ASSISTANT_PROMPT_VERSION,
                temperature=0.3,
                max_tokens=1024,
            )
        except LLMError:
            logger.exception("assistant_llm_failed")
            raise
        latency_ms = int((time.monotonic() - started) * 1000)
        logger.info(
            "assistant_reply",
            provider=resp.provider,
            model=resp.model,
            latency_ms=latency_ms,
        )
        return AssistantReply(
            content_md=resp.parsed.content_md,
            provider=resp.provider,
            model=resp.model,
            prompt_version=resp.prompt_version,
            latency_ms=latency_ms,
        )
