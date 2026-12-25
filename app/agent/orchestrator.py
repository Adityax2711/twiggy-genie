from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.agent.gemini_client import (
    AgentConfigurationError,
    GeminiAPIError,
    GeminiClient,
    GeminiRateLimitError,
    LLMClient,
)
from app.agent.mcp_client import (
    MCPClientError,
    TwiggyMCPClient,
    mcp_tools_to_gemini_declarations,
)
from app.agent.prompts import build_system_prompt
from app.core.config import get_settings
from app.models.conversation import Conversation
from app.services.conversation_service import (
    ConversationNotFoundError,
    append_message,
    create_conversation,
    get_user_conversation,
)
from app.services.profile_service import ProfileNotFoundError, get_user_profile


def _format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _build_history_messages(conversation: Conversation) -> list[dict[str, Any]]:
    """Build LLM message history from persisted conversation messages (excluding current turn)."""
    history: list[dict[str, Any]] = []
    for msg in conversation.messages:
        text = msg.content
        if msg.role == "assistant" and msg.tool_calls:
            # Summarize prior tool outputs (e.g., restaurant IDs, confirmation IDs, order IDs)
            # so multi-turn follow-ups retain exact references without inventing IDs.
            tool_summary = json.dumps(msg.tool_calls, ensure_ascii=False)
            text = f"{text}\n\n[Prior tool context: {tool_summary}]"
        history.append({"role": msg.role, "text": text})
    return history


def _chunk_text(text: str, chunk_size: int = 80) -> list[str]:
    if not text:
        return []
    return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]


async def run_agent_stream(
    *,
    db: Session,
    user_id: UUID,
    bearer_token: str,
    user_message: str,
    conversation_id: UUID | None = None,
    llm_client: LLMClient | None = None,
    mcp_client_factory: Callable[[str], TwiggyMCPClient] | None = None,
) -> AsyncIterator[str]:
    """Execute one agent turn over MCP and stream SSE events to the client."""
    settings = get_settings()

    try:
        if conversation_id is not None:
            conversation = get_user_conversation(db, user_id, conversation_id)
        else:
            conversation = create_conversation(db, user_id)
    except ConversationNotFoundError:
        yield _format_sse(
            "error",
            {"code": "conversation_not_found", "message": "Conversation not found."},
        )
        return

    yield _format_sse(
        "conversation",
        {"conversation_id": str(conversation.id)},
    )

    # Load prior history BEFORE appending the new user message.
    llm_messages = _build_history_messages(conversation)
    append_message(db, conversation, role="user", content=user_message)
    llm_messages.append({"role": "user", "text": user_message})

    try:
        profile = get_user_profile(db, user_id)
    except ProfileNotFoundError:
        profile = None
    system_instruction = build_system_prompt(profile)

    try:
        active_llm: LLMClient = llm_client if llm_client is not None else GeminiClient()
    except AgentConfigurationError as exc:
        yield _format_sse("error", {"code": "configuration_error", "message": str(exc)})
        return

    mcp_client = (
        mcp_client_factory(bearer_token)
        if mcp_client_factory is not None
        else TwiggyMCPClient(bearer_token)
    )

    executed_tool_calls: list[dict[str, Any]] = []
    previewed_in_this_turn = False
    final_response_text = ""

    try:
        async with mcp_client.connect() as connected_mcp:
            tools = await connected_mcp.discover_tools()
            declarations = mcp_tools_to_gemini_declarations(tools)
            yield _format_sse(
                "tools_discovered",
                {"tools": [tool.name for tool in tools]},
            )

            for _round in range(settings.AGENT_MAX_TOOL_ROUNDS):
                try:
                    turn = await active_llm.generate_turn(
                        system_instruction=system_instruction,
                        messages=llm_messages,
                        function_declarations=declarations,
                    )
                except GeminiRateLimitError as exc:
                    yield _format_sse(
                        "error", {"code": "rate_limit", "message": str(exc)}
                    )
                    return
                except GeminiAPIError as exc:
                    yield _format_sse(
                        "error", {"code": "llm_error", "message": str(exc)}
                    )
                    return

                if not turn.function_calls:
                    final_response_text = turn.text or (
                        "I couldn't generate a response. Please try rephrasing your request."
                    )
                    chunks = (
                        turn.text_chunks
                        if turn.text_chunks
                        else _chunk_text(final_response_text)
                    )
                    for chunk in chunks:
                        if chunk:
                            yield _format_sse("delta", {"text": chunk})
                    break

                # Record model's tool calls (preserving raw Gemini Content / thought_signature).
                llm_messages.append(
                    {
                        "role": "assistant",
                        "text": turn.text,
                        "raw_content": turn.raw_content,
                        "function_calls": [
                            {"name": fc.name, "args": fc.args}
                            for fc in turn.function_calls
                        ],
                    }
                )

                function_responses: list[dict[str, Any]] = []
                for fc in turn.function_calls:
                    yield _format_sse(
                        "tool_call",
                        {"tool": fc.name, "arguments": fc.args},
                    )

                    # Programmatic defense-in-depth: never allow preview_order and place_order
                    # in the same turn without an explicit user approval turn in between.
                    if fc.name == "place_order" and previewed_in_this_turn:
                        tool_result_is_error = True
                        tool_result_payload: Any = {
                            "error": (
                                "Order confirmation required: preview_order was called in this turn. "
                                "Present the order total and confirmation_id to the user and wait "
                                "for explicit approval in a subsequent message before calling place_order."
                            )
                        }
                    else:
                        if fc.name == "preview_order":
                            previewed_in_this_turn = True
                        result = await connected_mcp.call_tool(fc.name, fc.args)
                        tool_result_is_error = result.is_error
                        tool_result_payload = result.content

                    record = {
                        "tool": fc.name,
                        "arguments": fc.args,
                        "is_error": tool_result_is_error,
                        "result": tool_result_payload,
                    }
                    executed_tool_calls.append(record)
                    yield _format_sse("tool_result", record)

                    function_responses.append(
                        {
                            "name": fc.name,
                            "response": (
                                tool_result_payload
                                if isinstance(tool_result_payload, dict)
                                else {"result": tool_result_payload}
                            ),
                        }
                    )

                llm_messages.append(
                    {
                        "role": "tool",
                        "function_responses": function_responses,
                    }
                )
            else:
                final_response_text = (
                    "I reached the maximum number of tool steps for this request. "
                    "Please let me know how you'd like to proceed."
                )
                yield _format_sse("delta", {"text": final_response_text})

    except asyncio.CancelledError:
        # Client disconnected mid-stream; exit cleanly without leaking errors.
        return
    except MCPClientError as exc:
        yield _format_sse("error", {"code": "mcp_error", "message": str(exc)})
        return
    except GeminiRateLimitError as exc:
        yield _format_sse("error", {"code": "rate_limit", "message": str(exc)})
        return
    except GeminiAPIError as exc:
        yield _format_sse("error", {"code": "llm_error", "message": str(exc)})
        return
    except Exception:
        yield _format_sse(
            "error",
            {
                "code": "internal_error",
                "message": "An unexpected error occurred while processing your request.",
            },
        )
        return

    append_message(
        db,
        conversation,
        role="assistant",
        content=final_response_text,
        tool_calls=executed_tool_calls or None,
    )

    yield _format_sse(
        "done",
        {
            "conversation_id": str(conversation.id),
            "response": final_response_text,
            "tool_calls": executed_tool_calls,
        },
    )
