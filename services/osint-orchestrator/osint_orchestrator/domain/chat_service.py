"""Chat service — user ↔ LLM dialogue scoped to one scan.

The chat history is persisted so the user can come back tomorrow and continue
the conversation without losing context. Every assistant message carries the
provider+model+prompt_version that produced it (auditability).

History cap:
- We send up to N most-recent messages to the LLM. Older ones stay in the
  DB but are NOT sent (cost/latency control). A future enhancement could
  summarise older turns into a single system note.
"""

from __future__ import annotations

import time
from uuid import UUID

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis

from osint_common.llm.base import LLMError
from osint_common.llm.router import LLMRouter
from osint_orchestrator.db.models import ChatMessage, Scan, ScanRun, Target
from osint_orchestrator.domain.knowledge import MatchedKnowledge, match_for_dns
from osint_orchestrator.domain.llm_context_builder import build_context
from osint_orchestrator.domain.prompts import CHAT_PROMPT_VERSION, CHAT_SYSTEM
from osint_orchestrator.domain.web_search import WebRef, web_search
from osint_orchestrator.repositories.chat_messages import ChatMessageRepository

logger = structlog.get_logger(__name__)


# How many past messages to feed the LLM (excluding the current user msg).
_HISTORY_TURNS = 12


class ChatLLMOutput(BaseModel):
    # extra="ignore" so a leaked `reasoning`/`citations[]` doesn't reject
    # an otherwise valid reply on free-tier providers.
    model_config = ConfigDict(extra="ignore")
    content_md: str = Field(..., min_length=1, max_length=4000)


# Tiny lexical lookup table — message must reference one of these tokens
# (case-insensitive) before we'll burn a web_search call. Conservative on
# purpose: chitchat doesn't trigger network traffic.
_TOPIC_TRIGGERS: dict[str, str] = {
    "dmarc": "DMARC",
    "spf": "SPF",
    "dkim": "DKIM",
    "mta-sts": "MTA-STS",
    "mta_sts": "MTA-STS",
    "caa": "CAA",
    "dnssec": "DNSSEC",
    "ns ": "NS resilience",
}


def _collect_knowledge(runs: list[ScanRun]) -> list[MatchedKnowledge]:
    out: list[MatchedKnowledge] = []
    for r in runs:
        if r.status != "done" or r.engine_slug != "dns" or not r.normalized_output_json:
            continue
        out.extend(match_for_dns(r.normalized_output_json))
    return out


async def _maybe_web_search(
    *,
    message: str,
    knowledge: list[MatchedKnowledge],
    org_id: str,
    http: httpx.AsyncClient | None,
    redis: Redis | None,
) -> list[WebRef]:
    if http is None or redis is None:
        return []
    lower = message.lower()
    matched_topic: str | None = None
    for token, label in _TOPIC_TRIGGERS.items():
        if token in lower:
            matched_topic = label
            break
    if matched_topic is None:
        return []
    # Search for "<topic> best practices" — anchored to the topic the user
    # asked about, not the question verbatim (avoids PII in search query).
    try:
        return await web_search(
            query=f"{matched_topic} best practices configuration",
            org_id=org_id,
            http=http,
            redis=redis,
            max_results=3,
        )
    except Exception:
        logger.exception("chat_web_search_unexpected_error")
        return []


def _history_as_context(history: list[ChatMessage]) -> str:
    """Render past turns into a plain-text transcript the LLM can read.

    We intentionally DON'T use the provider's native multi-turn API — every
    provider does it differently and we want one prompt shape. This also
    keeps token accounting predictable.
    """
    if not history:
        return ""
    lines = ["# Historique de la conversation\n"]
    for m in history:
        prefix = "Utilisateur" if m.role == "user" else "OSINTIA"
        lines.append(f"\n## {prefix}\n{m.content_md.strip()}\n")
    return "".join(lines)


class ChatService:
    def __init__(self, router: LLMRouter, repo: ChatMessageRepository) -> None:
        self._router = router
        self._repo = repo

    async def send(
        self,
        *,
        target: Target,
        scan: Scan,
        runs: list[ScanRun],
        user_id: UUID,
        org_id: UUID,
        message: str,
        http: httpx.AsyncClient | None = None,
        redis: Redis | None = None,
    ) -> tuple[ChatMessage, ChatMessage]:
        """Persist the user message, call the LLM, persist the assistant reply.
        Returns (user_msg_row, assistant_msg_row).

        On LLM failure, the user message stays in DB and we raise — the route
        wraps the exception into a 502 so the SPA can show "service IA
        indisponible, ré-essayez".
        """
        user_row = await self._repo.append_user(
            scan_id=scan.id,
            org_id=org_id,
            user_id=user_id,
            content_md=message.strip(),
        )

        # Past N turns BEFORE the message we just inserted.
        all_history = await self._repo.list_for_scan(scan.id, limit=_HISTORY_TURNS + 1)
        # Drop the just-inserted user message — it goes into the prompt's "user" field.
        history_excl = [m for m in all_history if m.id != user_row.id][-_HISTORY_TURNS:]

        # Knowledge refs: always available, deterministic. Web refs: optional
        # and only if the user question mentions a topic we track (cheap
        # keyword check — avoids burning rate-limit on every chitchat message).
        knowledge = _collect_knowledge(runs)
        web_refs = await _maybe_web_search(
            message=message,
            knowledge=knowledge,
            org_id=str(org_id),
            http=http,
            redis=redis,
        )
        ctx = build_context(
            target=target,
            scan=scan,
            runs=runs,
            knowledge=knowledge,
            web_refs=web_refs,
        )
        history_text = _history_as_context(history_excl)
        user_prompt = (
            f"# Contexte du scan (JSON)\n{ctx.to_user_prompt()}\n"
            f"\n{history_text}"
            f"\n# Nouvelle question de l'utilisateur\n{message.strip()}"
        )

        started = time.monotonic()
        try:
            resp = await self._router.chat_structured(
                system=CHAT_SYSTEM,
                user=user_prompt,
                schema=ChatLLMOutput,
                prompt_version=CHAT_PROMPT_VERSION,
                temperature=0.3,
                max_tokens=1024,
            )
        except LLMError:
            logger.exception("chat_llm_failed", scan_id=str(scan.id))
            raise

        latency_ms = int((time.monotonic() - started) * 1000)
        assistant_row = await self._repo.append_assistant(
            scan_id=scan.id,
            org_id=org_id,
            content_md=resp.parsed.content_md,
            provider=resp.provider,
            model=resp.model,
            prompt_version=resp.prompt_version,
            latency_ms=latency_ms,
        )
        logger.info(
            "chat_reply",
            scan_id=str(scan.id),
            provider=resp.provider,
            model=resp.model,
            latency_ms=latency_ms,
        )
        return user_row, assistant_row
