from __future__ import annotations

import asyncio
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

        text_chunks: list[str] = []
        function_calls: list[LLMFunctionCall] = []

        try:
            stream = self._client.models.generate_content_stream(
                model=self.model,
                contents=contents,
                config=config,
            )
            for chunk in stream:
                if getattr(chunk, "text", None):
                    text_chunks.append(chunk.text)
                if getattr(chunk, "function_calls", None):
                    for fc in chunk.function_calls:
                        function_calls.append(
                            LLMFunctionCall(
                                name=fc.name,
                                args=dict(fc.args) if fc.args else {},
                            )
                        )
        except genai_errors.APIError as exc:
            status_code = getattr(exc, "code", None)
            if status_code == 429:
                raise GeminiRateLimitError(
                    "AI service is currently rate-limited. Please wait a moment and try again."
                ) from exc
            raise GeminiAPIError(
                "AI service failed to generate a response. Please try again."
            ) from exc
        except Exception as exc:
            raise GeminiAPIError(
                "AI service is temporarily unavailable. Please try again."
            ) from exc

        full_text = "".join(text_chunks).strip()
        return LLMTurnResponse(
            text=full_text,
            function_calls=function_calls,
            text_chunks=text_chunks,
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
