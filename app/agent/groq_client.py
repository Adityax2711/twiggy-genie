from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx2

from app.agent.gemini_client import (
    AgentConfigurationError,
    GeminiAPIError,
    GeminiRateLimitError,
    LLMFunctionCall,
    LLMTurnResponse,
)
from app.core.config import get_settings


def _clean_schema_for_openai(schema: Any) -> dict[str, Any]:
    """Convert Gemini-style nullable schema into standard OpenAI/Groq JSON Schema."""
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}
    cleaned: dict[str, Any] = {}
    for k, v in schema.items():
        if k == "nullable":
            continue
        if k == "properties" and isinstance(v, dict):
            cleaned["properties"] = {
                pn: _clean_schema_for_openai(ps) for pn, ps in v.items()
            }
        elif k == "items" and isinstance(v, dict):
            cleaned["items"] = _clean_schema_for_openai(v)
        else:
            cleaned[k] = v
    if "type" not in cleaned and "properties" in cleaned:
        cleaned["type"] = "object"
    return cleaned


def _build_groq_messages(
    system_instruction: str,
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    groq_messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_instruction}
    ]
    call_counter = 0
    pending_call_ids: list[tuple[str, str]] = []

    for msg in messages:
        role = msg.get("role", "user")
        if role == "assistant" and msg.get("function_calls"):
            tool_calls = []
            pending_call_ids = []
            for fc in msg["function_calls"]:
                call_counter += 1
                cid = f"call_{call_counter}"
                pending_call_ids.append((cid, fc["name"]))
                tool_calls.append(
                    {
                        "id": cid,
                        "type": "function",
                        "function": {
                            "name": fc["name"],
                            "arguments": json.dumps(fc.get("args") or {}),
                        },
                    }
                )
            groq_messages.append(
                {
                    "role": "assistant",
                    "content": msg.get("text") or None,
                    "tool_calls": tool_calls,
                }
            )
        elif role == "tool" and msg.get("function_responses"):
            for idx, fr in enumerate(msg["function_responses"]):
                cid = (
                    pending_call_ids[idx][0]
                    if idx < len(pending_call_ids)
                    else f"call_fallback_{idx}"
                )
                groq_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": cid,
                        "name": fr["name"],
                        "content": json.dumps(fr.get("response") or {}, ensure_ascii=False),
                    }
                )
        else:
            groq_messages.append(
                {
                    "role": "assistant" if role == "assistant" else "user",
                    "content": str(msg.get("text") or ""),
                }
            )
    return groq_messages


def _build_groq_tools(
    function_declarations: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    if not function_declarations:
        return None
    return [
        {
            "type": "function",
            "function": {
                "name": decl["name"],
                "description": decl.get("description", ""),
                "parameters": _clean_schema_for_openai(decl.get("parameters")),
            },
        }
        for decl in function_declarations
    ]


class GroqClient:
    """OpenAI-compatible Groq LLM client implementing the LLMClient protocol."""

    API_URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.GROQ_API_KEY
        self.model = model or settings.GROQ_MODEL
        self._timeout = timeout_seconds
        if not self._api_key or not self._api_key.strip():
            raise AgentConfigurationError(
                "GROQ_API_KEY is not configured. Set GROQ_API_KEY in your .env file."
            )

    FALLBACK_MODELS = (
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    )

    def _candidate_models(self) -> list[str]:
        models = [self.model]
        for m in self.FALLBACK_MODELS:
            if m not in models:
                models.append(m)
        return models

    def _generate_sync(
        self,
        system_instruction: str,
        messages: list[dict[str, Any]],
        function_declarations: list[dict[str, Any]],
    ) -> LLMTurnResponse:
        groq_messages = _build_groq_messages(system_instruction, messages)
        tools = _build_groq_tools(function_declarations)
        candidate_models = self._candidate_models()

        data: dict[str, Any] = {}
        used_model = self.model
        last_rate_limit_wait: float | None = None
        last_tool_use_error = False

        # Try each candidate model (each has its own independent Groq TPM/RPD bucket).
        # If all hit a brief TPM 429, wait once (up to 6s) and retry the primary model.
        for cycle in range(2):
            rate_limited_all = True
            last_tool_use_error = False
            for model_name in candidate_models:
                body: dict[str, Any] = {
                    "model": model_name,
                    "messages": groq_messages,
                    "temperature": 0.2,
                }
                if tools:
                    body["tools"] = tools
                    body["tool_choice"] = "auto"

                max_attempts = 2
                for attempt in range(1, max_attempts + 1):
                    try:
                        resp = httpx2.post(
                            self.API_URL,
                            headers={
                                "Authorization": f"Bearer {self._api_key.strip()}",
                                "Content-Type": "application/json",
                            },
                            json=body,
                            timeout=self._timeout,
                        )
                    except Exception as exc:
                        if attempt < max_attempts:
                            time.sleep(float(attempt))
                            continue
                        raise GeminiAPIError(
                            "AI service is temporarily unavailable. Please try again."
                        ) from exc

                    if resp.status_code == 429:
                        retry_after = resp.headers.get("retry-after")
                        try:
                            wait_s = float(retry_after) if retry_after else 3.0
                        except ValueError:
                            wait_s = 3.0
                        if last_rate_limit_wait is None or wait_s < last_rate_limit_wait:
                            last_rate_limit_wait = wait_s
                        # Break inner retry loop to try next fallback model immediately.
                        break

                    rate_limited_all = False
                    if resp.status_code in (401, 403):
                        raise GeminiAPIError(
                            "AI service authentication failed. Verify that GROQ_API_KEY is valid."
                        )
                    if resp.status_code == 413:
                        # Payload too large for this model's request/TPM tier; try next model.
                        last_rate_limit_wait = 2.0
                        break
                    if resp.status_code == 400 and "tool_use_failed" in resp.text:
                        last_tool_use_error = True
                        # Some Groq models intermittently emit malformed tool call JSON;
                        # fall through immediately to the next candidate model.
                        break
                    if resp.status_code in (500, 502, 503, 504) and attempt < max_attempts:
                        time.sleep(float(attempt))
                        continue
                    if resp.status_code >= 400:
                        from app.core.logging import log_security_event

                        log_security_event(
                            "groq_http_error",
                            model=model_name,
                            status_code=resp.status_code,
                        )
                        raise GeminiAPIError(
                            "AI service failed to generate a response. Please try again."
                        )

                    data = resp.json()
                    used_model = model_name
                    break

                if data:
                    break

            if data:
                break

            if last_tool_use_error and not rate_limited_all:
                raise GeminiAPIError(
                    "AI service failed to generate a response. Please try again."
                )

            if rate_limited_all:
                if cycle == 0 and last_rate_limit_wait is not None and last_rate_limit_wait <= 6.0:
                    time.sleep(min(max(last_rate_limit_wait, 1.0), 6.0))
                    continue
                raise GeminiRateLimitError(
                    "AI service is currently rate-limited. Please wait a moment and try again."
                )

        usage = data.get("usage") or {}
        prompt_tokens = int(usage["prompt_tokens"]) if "prompt_tokens" in usage and usage["prompt_tokens"] is not None else None
        completion_tokens = int(usage["completion_tokens"]) if "completion_tokens" in usage and usage["completion_tokens"] is not None else None
        total_tokens = int(usage["total_tokens"]) if "total_tokens" in usage and usage["total_tokens"] is not None else None

        choices = data.get("choices") or []
        if not choices:
            return LLMTurnResponse(
                text="",
                provider="groq",
                model=used_model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            )

        message = choices[0].get("message") or {}
        content_text = (message.get("content") or "").strip()
        function_calls: list[LLMFunctionCall] = []

        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            fn_name = fn.get("name")
            raw_args = fn.get("arguments") or "{}"
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                parsed_args = {}
            if fn_name:
                function_calls.append(
                    LLMFunctionCall(name=str(fn_name), args=parsed_args)
                )

        chunks = [content_text[i : i + 80] for i in range(0, len(content_text), 80)] if content_text else []
        return LLMTurnResponse(
            text=content_text,
            function_calls=function_calls,
            text_chunks=chunks,
            provider="groq",
            model=used_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    async def generate_turn(
        self,
        *,
        system_instruction: str,
        messages: list[dict[str, Any]],
        function_declarations: list[dict[str, Any]],
    ) -> LLMTurnResponse:
        return await asyncio.to_thread(
            self._generate_sync,
            system_instruction,
            messages,
            function_declarations,
        )
