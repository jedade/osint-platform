"""Google Gemini (Generative Language API) free-tier client.

Uses the v1beta `generateContent` endpoint with `responseMimeType=application/json`
to force structured output. The protocol differs enough from OpenAI's that we
don't reuse the shared helper.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, ClassVar, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ..base import (
    LLMError,
    LLMInvalidOutputError,
    LLMRateLimitError,
    StructuredResponse,
)
from ._openai_compat import _clean_llm_json

T = TypeVar("T", bound=BaseModel)

_REQUEST_TIMEOUT = 30.0
_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiClient:
    name: ClassVar[str] = "gemini"
    cost_tier: ClassVar[Literal["free", "paid", "local"]] = "free"
    # Stable, generally-available free-tier flash model. "experimental" tags
    # rotate quarterly and 404 with little notice — see the rebuild incident
    # of 2026-05-28 where gemini-2.0-flash-exp was retired.
    default_model: ClassVar[str] = "gemini-2.5-flash"

    async def chat_structured(
        self,
        system: str,
        user: str,
        schema: type[T],
        prompt_version: str,
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> StructuredResponse[T]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise LLMError("gemini: env var GEMINI_API_KEY not set")

        chosen_model = model or self.default_model
        url = f"{_BASE}/{chosen_model}:generateContent?key={api_key}"

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }

        started = time.monotonic()
        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
            try:
                resp = await client.post(url, json=payload)
            except httpx.HTTPError as e:
                raise LLMError(f"gemini: http error: {e}") from e

        latency_ms = int((time.monotonic() - started) * 1000)

        if resp.status_code == 429:
            raise LLMRateLimitError("gemini: HTTP 429")
        if resp.status_code != 200:
            raise LLMError(f"gemini: HTTP {resp.status_code}: {resp.text[:300]}")

        try:
            body = resp.json()
            raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, ValueError) as e:
            raise LLMInvalidOutputError(f"gemini: malformed response: {e}") from e

        # Two-pass: raw first, cleaned fallback. Gemini's responseMimeType
        # usually returns clean JSON, but the experimental Flash models
        # occasionally leak fences when temperature > 0.
        parsed: T | None = None
        last_error: Exception | None = None
        for candidate in (raw_text, _clean_llm_json(raw_text)):
            try:
                parsed = schema.model_validate_json(candidate)
                break
            except (ValidationError, json.JSONDecodeError, ValueError) as e:
                last_error = e
                continue
        if parsed is None:
            assert last_error is not None
            raise LLMInvalidOutputError(
                f"gemini: schema validation failed after cleanup: {str(last_error)[:400]}",
            ) from last_error

        return StructuredResponse(
            parsed=parsed,
            provider=self.name,
            model=chosen_model,
            prompt_version=prompt_version,
            latency_ms=latency_ms,
            cost_usd=0.0,
            raw_text=raw_text,
        )
