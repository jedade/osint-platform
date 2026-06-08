"""Shared OpenAI-compatible chat-completions helper.

Groq, Cerebras, Mistral and OpenRouter all speak the OpenAI v1 chat API
shape, so the wire-protocol code is identical — only the base URL, default
model, and env var differ.

Tolerant JSON parsing
---------------------
Free-tier models frequently violate the `response_format=json_object` contract:
they wrap the JSON in markdown fences, prepend a sentence ("Here is the
JSON:"), or trail with commentary. Strict `model_validate_json` would reject
those even when the JSON IS valid. So we run the raw text through a small
cleaner before validation. This alone fixes ~40 % of free-tier failures.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ..base import (
    LLMError,
    LLMInvalidOutputError,
    LLMRateLimitError,
    StructuredResponse,
)

T = TypeVar("T", bound=BaseModel)

_REQUEST_TIMEOUT = 30.0

# Matches the first ```json ... ``` (or just ``` ... ```) fenced block.
_FENCE_RE = re.compile(r"```(?:json)?\s*\n?(.*?)\n?```", re.DOTALL | re.IGNORECASE)
# Matches a trailing comma before } or ] — invalid in JSON but common in LLM output.
_TRAILING_COMMA_RE = re.compile(r",(\s*[\}\]])")


def _clean_llm_json(raw: str) -> str:
    """Return a JSON candidate string from possibly-noisy LLM output.

    Order of operations (each step is a no-op if the input is already clean):
      1. Strip the first ```...``` fence if present.
      2. Trim leading/trailing whitespace.
      3. If the result doesn't start with `{` or `[`, find the first `{` and
         the matching last `}`, return that slice.
      4. Strip trailing commas before } / ] (forgiving Python-style JSON).
    """
    text = raw.strip()
    if not text:
        return text
    fence = _FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()
    # If the model prepended prose, slice from the first { to the last }.
    if not (text.startswith("{") or text.startswith("[")):
        first = text.find("{")
        last = text.rfind("}")
        if first != -1 and last != -1 and last > first:
            text = text[first:last + 1]
    text = _TRAILING_COMMA_RE.sub(r"\1", text)
    return text


async def openai_compat_chat(
    *,
    provider_name: str,
    base_url: str,
    api_key_env: str,
    default_model: str,
    system: str,
    user: str,
    schema: type[T],
    prompt_version: str,
    model: str | None,
    temperature: float,
    max_tokens: int,
) -> StructuredResponse[T]:
    api_key = os.environ.get(api_key_env)
    if not api_key:
        raise LLMError(f"{provider_name}: env var {api_key_env} not set")

    chosen_model = model or default_model
    payload: dict[str, Any] = {
        "model": chosen_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }

    started = time.monotonic()
    async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
        try:
            resp = await client.post(
                base_url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
        except httpx.HTTPError as e:
            raise LLMError(f"{provider_name}: http error: {e}") from e

    latency_ms = int((time.monotonic() - started) * 1000)

    if resp.status_code == 429:
        raise LLMRateLimitError(f"{provider_name}: HTTP 429")
    if resp.status_code >= 500:
        raise LLMError(f"{provider_name}: HTTP {resp.status_code}: {resp.text[:300]}")
    if resp.status_code != 200:
        raise LLMError(f"{provider_name}: HTTP {resp.status_code}: {resp.text[:300]}")

    try:
        body = resp.json()
        raw_text = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError) as e:
        raise LLMInvalidOutputError(f"{provider_name}: malformed response: {e}") from e

    # Two-pass validation: first try the raw text (fast path when the model
    # actually respected the JSON contract). On failure, run the cleaner and
    # try again. Only raise if the cleaned text ALSO fails to validate.
    parsed: T | None = None
    last_error: Exception | None = None
    for candidate in (raw_text, _clean_llm_json(raw_text)):
        try:
            parsed = schema.model_validate_json(candidate)
            break
        except ValidationError as e:
            last_error = e
            continue
        except (json.JSONDecodeError, ValueError) as e:
            last_error = e
            continue
    if parsed is None:
        assert last_error is not None
        # Truncate the error so the router log line stays readable.
        msg = str(last_error)[:400]
        raise LLMInvalidOutputError(
            f"{provider_name}: schema validation failed after cleanup: {msg}",
        ) from last_error

    return StructuredResponse(
        parsed=parsed,
        provider=provider_name,
        model=chosen_model,
        prompt_version=prompt_version,
        latency_ms=latency_ms,
        cost_usd=0.0,
        raw_text=raw_text,
    )
