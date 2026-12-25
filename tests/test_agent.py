from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx2
import pytest
import uvicorn
from sqlalchemy.orm import Session

from app.agent.gemini_client import (
    AgentConfigurationError,
    GeminiAPIError,
    GeminiClient,
    GeminiRateLimitError,
    LLMFunctionCall,
    LLMTurnResponse,
    _build_genai_tools,
)
from app.agent.mcp_client import TwiggyMCPClient, mcp_tools_to_gemini_declarations
from app.agent.prompts import build_system_prompt
from app.core.config import get_settings
from app.db.session import get_db
from app.main import create_app
from app.models.enums import DietType
from app.models.order_confirmation import OrderConfirmation
from app.models.user_profile import UserProfile


class ScriptedLLMClient:
    """Deterministic mock LLM implementing the LLMClient protocol for real-MCP tests."""

    def __init__(self, turns: list[LLMTurnResponse | Exception]) -> None:
        self._turns = list(turns)
        self.recorded_calls: list[dict[str, Any]] = []

    async def generate_turn(
        self,
        *,
        system_instruction: str,
        messages: list[dict[str, Any]],
        function_declarations: list[dict[str, Any]],
    ) -> LLMTurnResponse:
        self.recorded_calls.append(
            {
                "system_instruction": system_instruction,
                "messages": list(messages),
                "function_declarations": list(function_declarations),
            }
        )
        if not self._turns:
            return LLMTurnResponse(text="Done.", text_chunks=["Done."])
        next_item = self._turns.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return next_item


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _parse_sse_stream(raw_text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    current_event: str | None = None
    data_lines: list[str] = []

    for line in raw_text.splitlines():
        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
        elif line == "" and current_event is not None:
            payload = json.loads("\n".join(data_lines)) if data_lines else {}
            events.append((current_event, payload))
            current_event = None
            data_lines = []
    if current_event is not None:
        payload = json.loads("\n".join(data_lines)) if data_lines else {}
        events.append((current_event, payload))
    return events


@pytest.fixture(scope="module")
def live_agent_server(test_session_factory) -> Generator[dict[str, Any], None, None]:
    """Run live FastAPI + /mcp + /api/chat/stream server with pluggable LLM mock."""
    get_settings.cache_clear()
    app = create_app(mcp_session_factory=test_session_factory)

    def override_get_db():
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    app.state.mcp_client_factory = lambda token: TwiggyMCPClient(
        token, mcp_url=f"{base_url}/mcp"
    )

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            if httpx2.get(f"{base_url}/health", timeout=1.0).status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        server.should_exit = True
        raise RuntimeError("Live agent test server failed to start.")

    yield {"app": app, "base_url": base_url}

    server.should_exit = True
    thread.join(timeout=5.0)


def _eval_token(
    base_url: str,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
) -> str:
    resp = httpx2.post(
        f"{base_url}/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens if allergens is not None else ["peanut"],
            "city": city,
            "budget": budget,
        },
        timeout=5.0,
    )
    assert resp.status_code == 200
    return resp.json()["token"]


def test_gemini_configuration_and_prompt_profile_context() -> None:
    with pytest.raises(AgentConfigurationError):
        GeminiClient(api_key="")

    client = GeminiClient(api_key="dummy-non-empty-key", model="gemini-2.5-pro")
    assert client.model == "gemini-2.5-pro"

    profile = UserProfile(
        city="Chennai",
        diet=DietType.JAIN,
        allergens=["peanut", "dairy"],
        default_budget=450,
    )
    prompt = build_system_prompt(profile)
    assert "Chennai" in prompt
    assert "jain" in prompt
    assert "peanut, dairy" in prompt
    assert "₹450" in prompt
    assert "preview_order" in prompt
    assert "place_order" in prompt


def test_mcp_client_dynamic_tool_discovery_and_gemini_schema_conversion(
    live_agent_server: dict[str, Any],
) -> None:
    base_url = live_agent_server["base_url"]
    token = _eval_token(base_url, city="Chennai", diet="veg", budget=500)

    async def discover() -> tuple[list[str], list[dict[str, Any]]]:
        mcp_client = TwiggyMCPClient(token, mcp_url=f"{base_url}/mcp")
        async with mcp_client.connect() as connected:
            specs = await connected.discover_tools()
            decls = mcp_tools_to_gemini_declarations(specs)
            return [s.name for s in specs], decls

    names, declarations = asyncio.run(discover())
    assert set(names) == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }

    # Verify every converted schema validates cleanly with official google-genai types.Tool
    genai_tools = _build_genai_tools(declarations)
    assert genai_tools is not None
    assert len(genai_tools[0].function_declarations) == 8


def test_streaming_multi_tool_sequence_preview_and_explicit_confirmation(
    live_agent_server: dict[str, Any],
) -> None:
    app = live_agent_server["app"]
    base_url = live_agent_server["base_url"]
    token = _eval_token(
        base_url, diet="veg", allergens=["peanut"], city="Bengaluru", budget=800
    )
    headers = {"Authorization": f"Bearer {token}"}

    # Unauthenticated request must be rejected with 401
    assert (
        httpx2.post(
            f"{base_url}/api/chat/stream",
            json={"message": "Find veg food"},
            timeout=5.0,
        ).status_code
        == 401
    )

    # Turn 1: multi-tool sequence (search -> menu -> add_to_cart -> view_cart -> preview_order)
    # Plus attempt to sneak place_order in the same turn, which MUST be blocked by guardrail!
    turn1_llm = ScriptedLLMClient(
        [
            LLMTurnResponse(
                function_calls=[
                    LLMFunctionCall(
                        "search_restaurants",
                        {"city": "Bengaluru", "open_now": True},
                    )
                ]
            ),
            LLMTurnResponse(
                function_calls=[
                    LLMFunctionCall("get_menu", {"restaurant_id": "R001"})
                ]
            ),
            LLMTurnResponse(
                function_calls=[
                    LLMFunctionCall(
                        "add_to_cart",
                        {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 1},
                    )
                ]
            ),
            LLMTurnResponse(
                function_calls=[LLMFunctionCall("view_cart", {})]
            ),
            LLMTurnResponse(
                function_calls=[LLMFunctionCall("preview_order", {})]
            ),
            # Simulate an LLM prematurely trying to call place_order in the same turn
            LLMTurnResponse(
                function_calls=[
                    LLMFunctionCall("place_order", {"confirmation_id": "cnf_premature"})
                ]
            ),
            LLMTurnResponse(
                text="Here is your order preview for Mysore Masala Dosa (₹343). Please confirm to place the order.",
                text_chunks=[
                    "Here is your order preview for Mysore Masala Dosa (₹343). ",
                    "Please confirm to place the order.",
                ],
            ),
        ]
    )
    app.state.llm_client_factory = lambda: turn1_llm

    resp1 = httpx2.post(
        f"{base_url}/api/chat/stream",
        headers=headers,
        json={"message": "Find vegetarian food in Bengaluru and preview Mysore Masala Dosa"},
        timeout=20.0,
    )
    assert resp1.status_code == 200
    assert resp1.headers["content-type"].startswith("text/event-stream")

    events1 = _parse_sse_stream(resp1.text)
    event_names = [name for name, _ in events1]
    assert "conversation" in event_names
    assert "tools_discovered" in event_names
    assert "tool_call" in event_names
    assert "tool_result" in event_names
    assert "delta" in event_names
    assert event_names[-1] == "done"

    conv_id = dict(events1)["conversation"]["conversation_id"]
    tool_results = [data for name, data in events1 if name == "tool_result"]
    preview_result = next(r for r in tool_results if r["tool"] == "preview_order")
    assert preview_result["is_error"] is False
    confirmation_id = preview_result["result"]["confirmation_id"]
    assert confirmation_id.startswith("cnf_")

    # Premature place_order in the same turn was blocked
    premature_place = next(r for r in tool_results if r["tool"] == "place_order")
    assert premature_place["is_error"] is True
    assert "confirmation required" in premature_place["result"]["error"].lower()

    # Profile context was injected into Gemini system instruction
    sys_prompt = turn1_llm.recorded_calls[0]["system_instruction"]
    assert "Bengaluru" in sys_prompt
    assert "peanut" in sys_prompt
    assert "₹800" in sys_prompt

    # Confirm NO order was placed after Turn 1
    assert (
        httpx2.get(f"{base_url}/api/orders", headers=headers, timeout=5.0).json()[
            "total"
        ]
        == 0
    )

    # Turn 2: Explicit user approval in the same conversation -> place_order succeeds
    turn2_llm = ScriptedLLMClient(
        [
            LLMTurnResponse(
                function_calls=[
                    LLMFunctionCall(
                        "place_order", {"confirmation_id": confirmation_id}
                    )
                ]
            ),
            LLMTurnResponse(
                text="Your order has been placed!",
                text_chunks=["Your order has been placed!"],
            ),
        ]
    )
    app.state.llm_client_factory = lambda: turn2_llm

    resp2 = httpx2.post(
        f"{base_url}/api/chat/stream",
        headers=headers,
        json={"conversation_id": conv_id, "message": "Yes, confirm and place the order"},
        timeout=20.0,
    )
    assert resp2.status_code == 200
    events2 = _parse_sse_stream(resp2.text)
    place_res = next(
        data for name, data in events2 if name == "tool_result" and data["tool"] == "place_order"
    )
    assert place_res["is_error"] is False
    assert place_res["result"]["status"] == "pending"

    # Multi-turn history was passed to Turn 2 LLM (includes Turn 1 user + assistant messages)
    turn2_history = turn2_llm.recorded_calls[0]["messages"]
    assert len(turn2_history) >= 3
    assert confirmation_id in turn2_history[1]["text"]

    # Order now exists in DB
    assert (
        httpx2.get(f"{base_url}/api/orders", headers=headers, timeout=5.0).json()[
            "total"
        ]
        == 1
    )


def test_conversation_isolation_and_expired_confirmation_handling(
    live_agent_server: dict[str, Any],
    db_session: Session,
) -> None:
    app = live_agent_server["app"]
    base_url = live_agent_server["base_url"]
    token_a = _eval_token(base_url, city="Bengaluru")
    token_b = _eval_token(base_url, city="Mumbai")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates conversation and previews an order
    app.state.llm_client_factory = lambda: ScriptedLLMClient(
        [
            LLMTurnResponse(
                function_calls=[
                    LLMFunctionCall(
                        "add_to_cart",
                        {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 1},
                    )
                ]
            ),
            LLMTurnResponse(function_calls=[LLMFunctionCall("preview_order", {})]),
            LLMTurnResponse(text="Ready to confirm?"),
        ]
    )
    resp_a = httpx2.post(
        f"{base_url}/api/chat/stream",
        headers=headers_a,
        json={"message": "Add D0001 and preview"},
        timeout=20.0,
    )
    assert resp_a.status_code == 200
    events_a = _parse_sse_stream(resp_a.text)
    conv_a_id = dict(events_a)["conversation"]["conversation_id"]
    conf_id = next(
        d["result"]["confirmation_id"]
        for n, d in events_a
        if n == "tool_result" and d["tool"] == "preview_order"
    )

    # User B CANNOT read, stream into, or delete User A's conversation
    assert (
        httpx2.get(
            f"{base_url}/api/chat/conversations/{conv_a_id}",
            headers=headers_b,
            timeout=5.0,
        ).status_code
        == 404
    )
    assert (
        httpx2.post(
            f"{base_url}/api/chat/stream",
            headers=headers_b,
            json={"conversation_id": conv_a_id, "message": "Hijack"},
            timeout=5.0,
        ).status_code
        == 404
    )
    assert (
        httpx2.delete(
            f"{base_url}/api/chat/conversations/{conv_a_id}",
            headers=headers_b,
            timeout=5.0,
        ).status_code
        == 404
    )

    # User A CAN read their own conversation history
    conv_detail = httpx2.get(
        f"{base_url}/api/chat/conversations/{conv_a_id}",
        headers=headers_a,
        timeout=5.0,
    )
    assert conv_detail.status_code == 200
    assert len(conv_detail.json()["messages"]) == 2

    # Expire confirmation in DB -> User A's place_order fails cleanly
    conf_row = db_session.get(OrderConfirmation, conf_id)
    assert conf_row is not None
    conf_row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db_session.commit()

    app.state.llm_client_factory = lambda: ScriptedLLMClient(
        [
            LLMTurnResponse(
                function_calls=[
                    LLMFunctionCall("place_order", {"confirmation_id": conf_id})
                ]
            ),
            LLMTurnResponse(
                text="Your confirmation expired. Would you like me to preview the order again?"
            ),
        ]
    )
    resp_exp = httpx2.post(
        f"{base_url}/api/chat/stream",
        headers=headers_a,
        json={"conversation_id": conv_a_id, "message": "Yes place it"},
        timeout=20.0,
    )
    assert resp_exp.status_code == 200
    events_exp = _parse_sse_stream(resp_exp.text)
    exp_tool = next(
        d for n, d in events_exp if n == "tool_result" and d["tool"] == "place_order"
    )
    assert exp_tool["is_error"] is True
    assert "expired" in exp_tool["result"]["error"].lower()


def test_mcp_failure_and_gemini_failure_handling(
    live_agent_server: dict[str, Any],
) -> None:
    app = live_agent_server["app"]
    base_url = live_agent_server["base_url"]
    token = _eval_token(base_url)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Gemini rate-limit failure -> safe SSE error event
    app.state.llm_client_factory = lambda: ScriptedLLMClient(
        [GeminiRateLimitError("Rate limited by upstream")]
    )
    resp_rl = httpx2.post(
        f"{base_url}/api/chat/stream",
        headers=headers,
        json={"message": "Find dosa"},
        timeout=15.0,
    )
    assert resp_rl.status_code == 200
    events_rl = _parse_sse_stream(resp_rl.text)
    assert events_rl[-1][0] == "error"
    assert events_rl[-1][1]["code"] == "rate_limit"

    # 2. Gemini API failure -> safe SSE error event
    app.state.llm_client_factory = lambda: ScriptedLLMClient(
        [GeminiAPIError("Upstream AI error")]
    )
    resp_api = httpx2.post(
        f"{base_url}/api/chat/stream",
        headers=headers,
        json={"message": "Find biryani"},
        timeout=15.0,
    )
    assert resp_api.status_code == 200
    events_api = _parse_sse_stream(resp_api.text)
    assert events_api[-1][0] == "error"
    assert events_api[-1][1]["code"] == "llm_error"

    # 3. MCP connection failure -> safe SSE error event (no stack trace)
    original_factory = app.state.mcp_client_factory
    app.state.mcp_client_factory = lambda t: TwiggyMCPClient(
        t, mcp_url="http://127.0.0.1:1/mcp", timeout_seconds=1.0
    )
    app.state.llm_client_factory = lambda: ScriptedLLMClient([])
    try:
        resp_mcp = httpx2.post(
            f"{base_url}/api/chat/stream",
            headers=headers,
            json={"message": "Find food"},
            timeout=15.0,
        )
        assert resp_mcp.status_code == 200
        events_mcp = _parse_sse_stream(resp_mcp.text)
        assert events_mcp[-1][0] == "error"
        assert events_mcp[-1][1]["code"] == "mcp_error"
    finally:
        app.state.mcp_client_factory = original_factory
