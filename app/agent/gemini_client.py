from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import get_settings


class AgentConfigurationError(Exception):
    """Raised when required Gemini configuration (e.g. GEMINI_API_KEY) is missing."""


class GeminiRateLimitError(Exception):
    """Raised when the Gemini API returns a rate-limit (429) response."""


class GeminiAPIError(Exception):
    """Safe, user-facing error raised when the Gemini API fails."""


@dataclass(frozen=True)
class LLMFunctionCall:
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class LLMTurnResponse:
    text: str = ""
    function_calls: list[LLMFunctionCall] = field(default_factory=list)
    text_chunks: list[str] = field(default_factory=list)
    raw_content: Any | None = None
    provider: str = ""
    model: str = ""
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class LLMClient(Protocol):
    """Protocol for replaceable LLM providers (Gemini in production, mockable in tests)."""

    async def generate_turn(
        self,
        *,
        system_instruction: str,
        messages: list[dict[str, Any]],
        function_declarations: list[dict[str, Any]],
    ) -> LLMTurnResponse: ...


def _build_genai_contents(messages: list[dict[str, Any]]) -> list[types.Content]:
    contents: list[types.Content] = []
    for msg in messages:
        if msg.get("raw_content") is not None:
            contents.append(msg["raw_content"])
            continue

        role = msg.get("role", "user")
        if role == "assistant":
            gemini_role = "model"
        elif role == "tool":
            gemini_role = "user"
        else:
            gemini_role = "user"

        parts: list[types.Part] = []
        if msg.get("text"):
            parts.append(types.Part.from_text(text=str(msg["text"])))
        for fc in msg.get("function_calls", []):
            parts.append(
                types.Part.from_function_call(
                    name=fc["name"],
                    args=dict(fc.get("args") or {}),
                )
            )
        for fr in msg.get("function_responses", []):
            response_payload = fr.get("response")
            if not isinstance(response_payload, dict):
                response_payload = {"result": response_payload}
            parts.append(
                types.Part.from_function_response(
                    name=fr["name"],
                    response=response_payload,
                )
            )
        if parts:
            contents.append(types.Content(role=gemini_role, parts=parts))
    return contents


def _build_genai_tools(
    function_declarations: list[dict[str, Any]],
) -> list[types.Tool] | None:
    if not function_declarations:
        return None
    decls = [
        types.FunctionDeclaration(
            name=decl["name"],
            description=decl.get("description", ""),
            parameters_json_schema=decl.get("parameters"),
        )
        for decl in function_declarations
    ]
    return [types.Tool(function_declarations=decls)]


class GeminiClient:
    """Official google-genai SDK wrapper with safe error handling and model configuration."""

    FALLBACK_MODELS = ("gemini-3.5-flash-lite",)

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL
        if not self._api_key or not self._api_key.strip():
            raise AgentConfigurationError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in your .env file."
            )
        self._client = genai.Client(api_key=self._api_key.strip())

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
        contents = _build_genai_contents(messages)
        tools = _build_genai_tools(function_declarations)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            temperature=0.2,
        )

        candidate_models = self._candidate_models()
        used_model = self.model
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        total_tokens: int | None = None
        text_chunks: list[str] = []
        function_calls: list[LLMFunctionCall] = []
        raw_parts: list[Any] = []
        succeeded = False
        last_error: Exception | None = None

        for model_name in candidate_models:
            max_attempts = 2
            for attempt in range(1, max_attempts + 1):
                text_chunks = []
                function_calls = []
                raw_parts = []
                prompt_tokens = None
                completion_tokens = None
                total_tokens = None
                try:
                    stream = self._client.models.generate_content_stream(
                        model=model_name,
                        contents=contents,
                        config=config,
                    )
                    for chunk in stream:
                        usage_meta = getattr(chunk, "usage_metadata", None)
                        if usage_meta is not None:
                            if getattr(usage_meta, "prompt_token_count", None) is not None:
                                prompt_tokens = int(usage_meta.prompt_token_count)
                            if getattr(usage_meta, "candidates_token_count", None) is not None:
                                completion_tokens = int(usage_meta.candidates_token_count)
                            if getattr(usage_meta, "total_token_count", None) is not None:
                                total_tokens = int(usage_meta.total_token_count)
                        candidates = getattr(chunk, "candidates", None) or []
                        for cand in candidates:
                            cand_content = getattr(cand, "content", None)
                            if cand_content is None:
                                continue
                            for part in getattr(cand_content, "parts", None) or []:
                                raw_parts.append(part)
                                if getattr(part, "text", None) and not getattr(
                                    part, "thought", False
                                ):
                                    text_chunks.append(part.text)
                                if getattr(part, "function_call", None):
                                    fc = part.function_call
                                    function_calls.append(
                                        LLMFunctionCall(
                                            name=fc.name,
                                            args=dict(fc.args) if fc.args else {},
                                        )
                                    )
                    used_model = model_name
                    succeeded = True
                    break
                except genai_errors.APIError as exc:
                    last_error = exc
                    status_code = getattr(exc, "code", None)
                    err_status = str(getattr(exc, "status", "") or "").upper()
                    if status_code in (401, 403) or "API_KEY_INVALID" in str(exc) or err_status == "UNAUTHENTICATED":
                        raise GeminiAPIError(
                            "AI service authentication failed. Verify that GEMINI_API_KEY is valid."
                        ) from exc
                    if status_code == 429:
                        last_error = GeminiRateLimitError(
                            "AI service is currently rate-limited. Please wait a moment and try again."
                        )
                        break
                    if status_code in (404, 500, 503):
                        if status_code in (500, 503) and attempt < max_attempts:
                            time.sleep(float(attempt))
                            continue
                        # Fall through immediately to next Gemini candidate model.
                        break
                    raise GeminiAPIError(
                        "AI service failed to generate a response. Please try again."
                    ) from exc
                except Exception as exc:
                    raise GeminiAPIError(
                        "AI service is temporarily unavailable. Please try again."
                    ) from exc
            if succeeded:
                break

        if not succeeded:
            if isinstance(last_error, GeminiRateLimitError):
                raise last_error
            raise GeminiAPIError(
                "AI service failed to generate a response. Please try again."
            ) from last_error

        full_text = "".join(text_chunks).strip()
        raw_content = (
            types.Content(role="model", parts=raw_parts) if raw_parts else None
        )
        return LLMTurnResponse(
            text=full_text,
            function_calls=function_calls,
            text_chunks=text_chunks,
            raw_content=raw_content,
            provider="gemini",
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
