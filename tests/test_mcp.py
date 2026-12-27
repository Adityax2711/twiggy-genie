from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx2
import pytest
import uvicorn
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.main import create_app
from app.models.dish import Dish
from app.models.order import Order
from app.models.order_confirmation import OrderConfirmation
from app.models.restaurant import Restaurant
from app.services.confirmation_service import consume_confirmation_and_place_order

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def live_mcp_url(test_session_factory) -> Generator[str, None, None]:
    """Run the real FastAPI + Streamable HTTP MCP server on a local ephemeral port."""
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
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            resp = httpx2.get(f"{base_url}/health", timeout=1.0)
            if resp.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        server.should_exit = True
        raise RuntimeError("Live MCP test server failed to start.")

    yield base_url

    server.should_exit = True
    thread.join(timeout=5.0)


def _issue_eval_token(base_url: str, *, diet: str = "veg", city: str = "Bengaluru") -> str:
    resp = httpx2.post(
        f"{base_url}/api/eval/token",
        json={
            "diet": diet,
            "allergens": ["peanut"],
            "city": city,
            "budget": 1000,
        },
        timeout=5.0,
    )
    assert resp.status_code == 200
    return resp.json()["token"]


def _parse_tool_result(result: Any) -> tuple[bool, Any]:
    is_err = bool(getattr(result, "is_error", getattr(result, "isError", False)))
    if is_err:
        text_parts = [
            getattr(block, "text", str(block)) for block in (result.content or [])
        ]
        return True, " ".join(text_parts)
    structured = getattr(
        result,
        "structured_content",
        getattr(result, "structuredContent", None),
    )
    if structured is not None:
        return False, structured
    text_parts = [
        getattr(block, "text", "") for block in (result.content or [])
    ]
    raw = "\n".join(text_parts).strip()
    try:
        return False, json.loads(raw)
    except json.JSONDecodeError:
        return False, raw


async def _mcp_call(
    base_url: str,
    token: str,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
) -> tuple[bool, Any]:
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=15.0) as http_client:
        async with streamable_http_client(
            f"{base_url}/mcp", http_client=http_client
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments or {})
                return _parse_tool_result(result)


async def _mcp_list_tools(base_url: str, token: str) -> set[str]:
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=15.0) as http_client:
        async with streamable_http_client(
            f"{base_url}/mcp", http_client=http_client
        ) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                return {t.name for t in tools_resp.tools}


def test_mcp_authentication_and_tool_discovery(live_mcp_url: str) -> None:
    # /health continues working alongside /mcp
    assert httpx2.get(f"{live_mcp_url}/health", timeout=5.0).status_code == 200

    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }
    common_headers = {"Accept": "application/json, text/event-stream"}

    # Missing token -> 401
    missing = httpx2.post(
        f"{live_mcp_url}/mcp", json=init_body, headers=common_headers, timeout=5.0
    )
    assert missing.status_code == 401

    # Invalid token -> 401
    invalid = httpx2.post(
        f"{live_mcp_url}/mcp",
        json=init_body,
        headers={**common_headers, "Authorization": "Bearer not-a-real-jwt"},
        timeout=5.0,
    )
    assert invalid.status_code == 401

    # Expired token -> 401
    token = _issue_eval_token(live_mcp_url)
    me = httpx2.get(
        f"{live_mcp_url}/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5.0,
    )
    assert me.status_code == 200
    expired_token = create_access_token(
        me.json()["id"], expires_delta=timedelta(seconds=-10)
    )
    expired = httpx2.post(
        f"{live_mcp_url}/mcp",
        json=init_body,
        headers={**common_headers, "Authorization": f"Bearer {expired_token}"},
        timeout=5.0,
    )
    assert expired.status_code == 401

    # Valid evaluation token -> protocol initialization & exact 8 tools discovered
    discovered = asyncio.run(_mcp_list_tools(live_mcp_url, token))
    assert discovered == EXPECTED_TOOLS


def test_mcp_restaurants_and_menu_tools(live_mcp_url: str) -> None:
    token = _issue_eval_token(live_mcp_url)

    is_err, res = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token,
            "search_restaurants",
            {"city": "Bengaluru", "open_now": True},
        )
    )
    assert not is_err
    assert res["total"] > 0
    assert all(
        r["city"] == "Bengaluru" and r["is_open"] is True for r in res["restaurants"]
    )

    is_err, menu = asyncio.run(
        _mcp_call(live_mcp_url, token, "get_menu", {"restaurant_id": "R001"})
    )
    assert not is_err
    assert menu["restaurant"]["id"] == "R001"
    assert menu["total"] == 25
    assert any(d["id"] == "D0001" for d in menu["dishes"])

    # Invalid restaurant -> clean tool error
    is_err, err_msg = asyncio.run(
        _mcp_call(live_mcp_url, token, "get_menu", {"restaurant_id": "R999"})
    )
    assert is_err
    assert "not found" in str(err_msg).lower()

    # Invalid dish -> clean tool error
    is_err, err_msg = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token,
            "add_to_cart",
            {"restaurant_id": "R001", "dish_id": "D9999", "quantity": 1},
        )
    )
    assert is_err
    assert "not found" in str(err_msg).lower()

    # Dish belonging to different restaurant -> rejected
    is_err, err_msg = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token,
            "add_to_cart",
            {"restaurant_id": "R002", "dish_id": "D0001", "quantity": 1},
        )
    )
    assert is_err
    assert "does not belong" in str(err_msg).lower()


def test_mcp_cart_isolation_and_validations(
    live_mcp_url: str,
    db_session: Session,
) -> None:
    token_a = _issue_eval_token(live_mcp_url, city="Bengaluru")
    token_b = _issue_eval_token(live_mcp_url, city="Mumbai")

    # Add item with quantity 2 for User A
    is_err, cart_a = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "add_to_cart",
            {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 2},
        )
    )
    assert not is_err
    assert cart_a["restaurant_id"] == "R001"
    assert cart_a["item_count"] == 2

    # View cart for User A vs User B (strict isolation)
    is_err, viewed_a = asyncio.run(_mcp_call(live_mcp_url, token_a, "view_cart"))
    assert not is_err and viewed_a["item_count"] == 2

    is_err, viewed_b = asyncio.run(_mcp_call(live_mcp_url, token_b, "view_cart"))
    assert not is_err and viewed_b["item_count"] == 0 and viewed_b["items"] == []

    # Invalid quantity -> rejected
    is_err, _ = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "add_to_cart",
            {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 0},
        )
    )
    assert is_err

    # Multi-restaurant cart allowed (R002 dish alongside R001)
    r002_dish = db_session.execute(
        select(Dish).where(Dish.restaurant_id == "R002", Dish.is_available.is_(True))
    ).scalars().first()
    assert r002_dish is not None
    is_err, multi_cart = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "add_to_cart",
            {"restaurant_id": "R002", "dish_id": r002_dish.id, "quantity": 1},
        )
    )
    assert not is_err
    assert multi_cart["is_multi_restaurant"] is True
    assert multi_cart["restaurant_count"] == 2
    assert {g["restaurant_id"] for g in multi_cart["restaurant_groups"]} == {"R001", "R002"}

    # Closed restaurant -> rejected
    closed_r = db_session.execute(
        select(Restaurant).where(Restaurant.is_open.is_(False))
    ).scalars().first()
    assert closed_r is not None
    closed_d = db_session.execute(
        select(Dish).where(Dish.restaurant_id == closed_r.id)
    ).scalars().first()
    assert closed_d is not None
    is_err, closed_err = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_b,
            "add_to_cart",
            {"restaurant_id": closed_r.id, "dish_id": closed_d.id, "quantity": 1},
        )
    )
    assert is_err
    assert "closed" in str(closed_err).lower()

    # Unavailable dish -> rejected
    d0008 = db_session.get(Dish, "D0008")
    assert d0008 is not None
    d0008.is_available = False
    db_session.commit()
    try:
        is_err, unavail_err = asyncio.run(
            _mcp_call(
                live_mcp_url,
                token_b,
                "add_to_cart",
                {"restaurant_id": "R001", "dish_id": "D0008", "quantity": 1},
            )
        )
        assert is_err
        assert "unavailable" in str(unavail_err).lower()
    finally:
        d0008.is_available = True
        db_session.commit()


def test_mcp_confirmation_safety_order_tracking_and_cancellation(
    live_mcp_url: str,
    db_session: Session,
) -> None:
    token_a = _issue_eval_token(live_mcp_url)
    token_b = _issue_eval_token(live_mcp_url)

    # User A adds D0001 and calls preview_order
    is_err, _ = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "add_to_cart",
            {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 1},
        )
    )
    assert not is_err

    is_err, preview = asyncio.run(_mcp_call(live_mcp_url, token_a, "preview_order"))
    assert not is_err
    confirmation_id = preview["confirmation_id"]
    assert confirmation_id.startswith("cnf_")
    assert preview["requires_user_confirmation"] is True

    # Preview MUST NOT place an order
    orders_before = httpx2.get(
        f"{live_mcp_url}/api/orders",
        headers={"Authorization": f"Bearer {token_a}"},
        timeout=5.0,
    ).json()
    assert orders_before["total"] == 0

    # User B cannot use User A's confirmation_id
    is_err, cross_err = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_b,
            "place_order",
            {"confirmation_id": confirmation_id},
        )
    )
    assert is_err
    assert "invalid confirmation" in str(cross_err).lower()

    # Expired confirmation rejected
    conf_row = db_session.get(OrderConfirmation, confirmation_id)
    assert conf_row is not None
    original_expiry = conf_row.expires_at
    conf_row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.commit()

    is_err, exp_err = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "place_order",
            {"confirmation_id": confirmation_id},
        )
    )
    assert is_err
    assert "expired" in str(exp_err).lower()

    # Restore expiry, then mutate cart -> changed cart must be rejected
    conf_row.expires_at = original_expiry
    db_session.commit()
    is_err, _ = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "add_to_cart",
            {"restaurant_id": "R001", "dish_id": "D0008", "quantity": 1},
        )
    )
    assert not is_err

    is_err, changed_err = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "place_order",
            {"confirmation_id": confirmation_id},
        )
    )
    assert is_err
    assert "changed" in str(changed_err).lower()

    # Get fresh preview after cart change -> place_order succeeds
    is_err, fresh_preview = asyncio.run(
        _mcp_call(live_mcp_url, token_a, "preview_order")
    )
    assert not is_err
    fresh_conf_id = fresh_preview["confirmation_id"]

    is_err, placed = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "place_order",
            {"confirmation_id": fresh_conf_id},
        )
    )
    assert not is_err
    assert placed["status"] == "pending"
    assert placed["total_amount"] == fresh_preview["total_amount"]
    order_id = placed["order_id"]

    # Reused confirmation rejected
    is_err, reuse_err = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "place_order",
            {"confirmation_id": fresh_conf_id},
        )
    )
    assert is_err
    assert "already been used" in str(reuse_err).lower()

    # Track order for User A succeeds; User B rejected
    is_err, tracked = asyncio.run(
        _mcp_call(live_mcp_url, token_a, "track_order", {"order_id": order_id})
    )
    assert not is_err
    assert tracked["order_id"] == order_id
    assert tracked["status"] == "pending"
    assert len(tracked["status_history"]) == 1
    assert tracked["estimated_delivery_minutes"] > 0

    is_err, track_other = asyncio.run(
        _mcp_call(live_mcp_url, token_b, "track_order", {"order_id": order_id})
    )
    assert is_err
    assert "not found" in str(track_other).lower()

    # Cancel eligible pending order succeeds
    is_err, cancelled = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "cancel_order",
            {"order_id": order_id, "reason": "Ordered by mistake"},
        )
    )
    assert not is_err
    assert cancelled["status"] == "cancelled"

    # Place a second order, advance to preparing, and verify ineligible cancellation is rejected
    assert not asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "add_to_cart",
            {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 1},
        )
    )[0]
    _, p2 = asyncio.run(_mcp_call(live_mcp_url, token_a, "preview_order"))
    _, o2 = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "place_order",
            {"confirmation_id": p2["confirmation_id"]},
        )
    )
    o2_id = o2["order_id"]
    for st in ["confirmed", "preparing"]:
        r = httpx2.post(
            f"{live_mcp_url}/api/orders/{o2_id}/status",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"status": st},
            timeout=5.0,
        )
        assert r.status_code == 200

    is_err, cancel_ineligible = asyncio.run(
        _mcp_call(
            live_mcp_url,
            token_a,
            "cancel_order",
            {"order_id": o2_id, "reason": "Too late"},
        )
    )
    assert is_err
    assert "cannot transition" in str(cancel_ineligible).lower()


def test_mcp_concurrent_duplicate_place_order_prevented(
    live_mcp_url: str,
    test_session_factory,
    db_session: Session,
) -> None:
    token = _issue_eval_token(live_mcp_url)
    me = httpx2.get(
        f"{live_mcp_url}/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5.0,
    ).json()

    assert not asyncio.run(
        _mcp_call(
            live_mcp_url,
            token,
            "add_to_cart",
            {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 1},
        )
    )[0]
    is_err, preview = asyncio.run(_mcp_call(live_mcp_url, token, "preview_order"))
    assert not is_err
    conf_id = preview["confirmation_id"]

    from uuid import UUID

    user_uuid = UUID(me["id"])

    def attempt_place() -> str:
        session = test_session_factory()
        try:
            consume_confirmation_and_place_order(session, user_uuid, conf_id)
            return "ok"
        except Exception as exc:
            session.rollback()
            return f"err:{type(exc).__name__}"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(attempt_place)
        f2 = pool.submit(attempt_place)
        results = [f1.result(), f2.result()]

    assert results.count("ok") == 1
    assert sum(1 for r in results if r.startswith("err:")) == 1

    order_count = db_session.execute(
        select(func.count(Order.id)).where(Order.user_id == user_uuid)
    ).scalar_one()
    assert order_count == 1
