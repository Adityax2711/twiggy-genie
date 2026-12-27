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
    LLMTurnResponse,
)
from app.agent.groq_client import GroqClient
from app.agent.mcp_client import (
    MCPClientError,
    TwiggyMCPClient,
    mcp_tools_to_gemini_declarations,
)
from app.agent.prompts import build_system_prompt
from app.core.config import get_settings
from app.core.logging import log_security_event
from app.models.conversation import Conversation
from app.services.conversation_service import (
    ConversationNotFoundError,
    append_message,
    create_conversation,
    get_user_conversation,
)
from app.services.profile_service import ProfileNotFoundError, get_user_profile


class FallbackLLMClient:
    """Calls the primary LLM provider and safely falls back to secondary on failure."""

    def __init__(
        self,
        primary: LLMClient,
        fallback: LLMClient | None = None,
        *,
        primary_name: str = "gemini",
        fallback_name: str = "groq",
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._primary_name = primary_name
        self._fallback_name = fallback_name
        self.fallback_used = False

    async def generate_turn(
        self,
        *,
        system_instruction: str,
        messages: list[dict[str, Any]],
        function_declarations: list[dict[str, Any]],
    ) -> LLMTurnResponse:
        # When switching providers mid-conversation, drop provider-specific raw_content objects.
        try:
            return await self._primary.generate_turn(
                system_instruction=system_instruction,
                messages=messages,
                function_declarations=function_declarations,
            )
        except (GeminiRateLimitError, GeminiAPIError, AgentConfigurationError) as exc:
            if self._fallback is None:
                raise
            self.fallback_used = True
            log_security_event(
                "llm_provider_fallback",
                primary=self._primary_name,
                fallback=self._fallback_name,
                reason=type(exc).__name__,
            )
            sanitized_messages = [
                {k: v for k, v in msg.items() if k != "raw_content"}
                for msg in messages
            ]
            return await self._fallback.generate_turn(
                system_instruction=system_instruction,
                messages=sanitized_messages,
                function_declarations=function_declarations,
            )


def build_default_llm_client(provider_override: str | None = None) -> LLMClient:
    """Build the configured primary LLM client with automatic fallback when available."""
    settings = get_settings()
    preferred = (provider_override or settings.LLM_PROVIDER).strip().lower()
    order = ("groq", "gemini") if preferred == "groq" else ("gemini", "groq")

    available: list[tuple[str, LLMClient]] = []
    config_errors: list[AgentConfigurationError] = []
    for name in order:
        try:
            client: LLMClient = GroqClient() if name == "groq" else GeminiClient()
            available.append((name, client))
        except AgentConfigurationError as exc:
            config_errors.append(exc)

    if not available:
        if config_errors:
            raise config_errors[0]
        raise AgentConfigurationError(
            "No LLM provider is configured. Set GEMINI_API_KEY (primary) or GROQ_API_KEY (fallback)."
        )

    if len(available) == 1:
        return available[0][1]

    return FallbackLLMClient(
        primary=available[0][1],
        fallback=available[1][1],
        primary_name=available[0][0],
        fallback_name=available[1][0],
    )


def _format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _compact_tool_payload_for_llm(tool_name: str, payload: Any) -> Any:
    """Return a token-efficient version of large MCP tool results for LLM context.

    Preserves all IDs, prices, dietary/allergen safety metadata, confirmation IDs,
    and totals while stripping verbose fields so free-tier TPM limits aren't exceeded.
    """
    if not isinstance(payload, dict):
        return payload

    if tool_name == "search_restaurants" and isinstance(payload.get("restaurants"), list):
        compact_restaurants = []
        for r in payload["restaurants"][:10]:
            if not isinstance(r, dict):
                continue
            item: dict[str, Any] = {
                "id": r.get("id"),
                "name": r.get("name"),
                "cuisine": r.get("cuisine"),
                "rating": r.get("rating"),
                "price_band": r.get("price_band"),
                "is_open": r.get("is_open"),
                "open_hours": r.get("open_hours"),
                "city": r.get("city"),
            }
            compact_restaurants.append(item)
        return {
            "count": payload.get("total", payload.get("count", len(payload["restaurants"]))),
            "shown": len(compact_restaurants),
            "restaurants": compact_restaurants,
        }

    if tool_name == "get_menu" and isinstance(payload.get("dishes"), list):
        rest = payload.get("restaurant")
        compact_rest = (
            {
                "id": rest.get("id"),
                "name": rest.get("name"),
                "cuisine": rest.get("cuisine"),
                "rating": rest.get("rating"),
                "is_open": rest.get("is_open"),
            }
            if isinstance(rest, dict)
            else rest
        )
        compact_dishes = []
        for d in payload["dishes"][:16]:
            if not isinstance(d, dict):
                continue
            dish_item: dict[str, Any] = {
                "id": d.get("id"),
                "name": d.get("name"),
                "price": d.get("price"),
                "rating": d.get("rating"),
                "spice_level": d.get("spice_level"),
                "prep_minutes": d.get("prep_minutes"),
                "veg_type": d.get("veg_type"),
                "jain_friendly": d.get("jain_friendly"),
                "allergens": d.get("allergens"),
                "is_available": d.get("is_available"),
                "is_safe_for_user": d.get("is_safe_for_user"),
            }
            if d.get("safety_warning"):
                dish_item["safety_warning"] = d.get("safety_warning")
            compact_dishes.append(dish_item)
        return {
            "restaurant": compact_rest,
            "count": payload.get("total", payload.get("count", len(payload["dishes"]))),
            "shown": len(compact_dishes),
            "dishes": compact_dishes,
        }

    return payload


def _summarize_tool_calls_for_history(tool_calls: list[dict[str, Any]]) -> str:
    """Create a compact JSON summary of prior tool calls for multi-turn memory.

    Always preserves critical state such as confirmation_id, order_id, and totals.
    """
    summaries: list[dict[str, Any]] = []
    for tc in tool_calls[-6:]:
        tool_name = str(tc.get("tool", ""))
        result = tc.get("result")
        compact_result: Any
        if isinstance(result, dict):
            if tool_name == "search_restaurants":
                compact_result = {
                    "count": result.get("count"),
                    "restaurant_ids": [
                        f"{r.get('id')}:{r.get('name')}"
                        for r in (result.get("restaurants") or [])[:5]
                        if isinstance(r, dict)
                    ],
                }
            elif tool_name == "get_menu":
                rest = result.get("restaurant") or {}
                compact_result = {
                    "restaurant_id": rest.get("id") if isinstance(rest, dict) else None,
                    "dish_ids": [
                        f"{d.get('id')}:{d.get('name')}(₹{d.get('price')})"
                        for d in (result.get("dishes") or [])[:6]
                        if isinstance(d, dict)
                    ],
                }
            elif tool_name in ("add_to_cart", "view_cart"):
                compact_result = {
                    "restaurant_id": result.get("restaurant_id"),
                    "subtotal": result.get("subtotal"),
                    "item_count": result.get("item_count"),
                    "items": [
                        f"{it.get('dish_id')}:{it.get('dish_name')}x{it.get('quantity')}"
                        for it in (result.get("items") or [])[:6]
                        if isinstance(it, dict)
                    ],
                }
            else:
                # Keep preview_order / place_order / track_order / cancel_order intact
                # so confirmation_id, order_id, and server totals are never truncated.
                compact_result = result
        else:
            compact_result = result
        summaries.append(
            {
                "tool": tool_name,
                "arguments": tc.get("arguments"),
                "is_error": tc.get("is_error", False),
                "result": compact_result,
            }
        )
    return json.dumps(summaries, ensure_ascii=False)


def _build_history_messages(conversation: Conversation) -> list[dict[str, Any]]:
    """Build LLM message history from persisted conversation messages (excluding current turn)."""
    history: list[dict[str, Any]] = []
    # Keep the most recent 10 messages so prompt size stays well within free-tier TPM limits.
    for msg in conversation.messages[-10:]:
        text = msg.content
        if msg.role == "assistant" and msg.tool_calls:
            # Summarize prior tool outputs (e.g., restaurant IDs, confirmation IDs, order IDs)
            # so multi-turn follow-ups retain exact references without bloating token count.
            tool_summary = _summarize_tool_calls_for_history(msg.tool_calls)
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

    # Supply authenticated recent order context for order-history & personalization queries.
    recent_orders_summary: list[dict[str, Any]] = []
    try:
        from app.services.order_service import list_user_orders

        _, recent_orders = list_user_orders(db, user_id, limit=5, offset=0)
        for o in recent_orders:
            recent_orders_summary.append(
                {
                    "order_id": str(o.id),
                    "restaurant_id": o.restaurant_id,
                    "restaurant_name": o.restaurant.name if getattr(o, "restaurant", None) else o.restaurant_id,
                    "status": o.status.value,
                    "total_amount": o.total_amount,
                    "items": [
                        {
                            "dish_id": it.dish_id,
                            "dish_name": it.dish_name,
                            "quantity": it.quantity,
                        }
                        for it in o.items
                    ],
                }
            )
    except Exception:
        recent_orders_summary = []

    system_instruction = build_system_prompt(
        profile,
        recent_orders_summary=recent_orders_summary or None,
    )

    try:
        active_llm: LLMClient = (
            llm_client if llm_client is not None else build_default_llm_client()
        )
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
    usage_provider = ""
    usage_model = ""
    prompt_tokens_total = 0
    completion_tokens_total = 0
    total_tokens_total = 0
    saw_token_usage = False
    llm_rounds = 0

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

                llm_rounds += 1
                if turn.provider:
                    usage_provider = turn.provider
                if turn.model:
                    usage_model = turn.model
                if turn.prompt_tokens is not None:
                    prompt_tokens_total += turn.prompt_tokens
                    saw_token_usage = True
                if turn.completion_tokens is not None:
                    completion_tokens_total += turn.completion_tokens
                    saw_token_usage = True
                if turn.total_tokens is not None:
                    total_tokens_total += turn.total_tokens
                    saw_token_usage = True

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

                    compact_for_llm = _compact_tool_payload_for_llm(
                        fc.name, tool_result_payload
                    )
                    function_responses.append(
                        {
                            "name": fc.name,
                            "response": (
                                compact_for_llm
                                if isinstance(compact_for_llm, dict)
                                else {"result": compact_for_llm}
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

    usage_summary: dict[str, Any] = {
        "provider": usage_provider or None,
        "model": usage_model or None,
        "llm_rounds": llm_rounds,
        "fallback_used": bool(getattr(active_llm, "fallback_used", False)),
        "prompt_tokens": prompt_tokens_total if saw_token_usage else None,
        "completion_tokens": completion_tokens_total if saw_token_usage else None,
        "total_tokens": total_tokens_total if saw_token_usage else None,
    }

    yield _format_sse(
        "done",
        {
            "conversation_id": str(conversation.id),
            "response": final_response_text,
            "tool_calls": executed_tool_calls,
            "usage": usage_summary,
        },
    )
