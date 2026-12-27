import anyio
import httpx2
from fastapi.testclient import TestClient
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.agent.prompts import build_system_prompt
from app.main import create_app
from app.services.profile_service import get_user_profile


def test_guest_profile_creation_and_jwt_validity(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/guest-profile",
        json={
            "full_name": "Aditya Raj",
            "email": "aditya.onboarding@example.com",
            "diet": "jain",
            "allergens": ["Peanut", "Dairy"],
            "default_budget": 650,
            "city": "Delhi",
            "address": "12 Connaught Place, New Delhi",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["token_type"] == "bearer"
    token = data["access_token"]
    assert token
    assert data["user"]["email"] == "aditya.onboarding@example.com"
    assert data["profile"]["full_name"] == "Aditya Raj"
    assert data["profile"]["diet"] == "jain"
    assert data["profile"]["allergens"] == ["peanut", "dairy"]
    assert data["profile"]["default_budget"] == 650
    assert data["profile"]["city"] == "Delhi"
    assert data["profile"]["address"] == "12 Connaught Place, New Delhi"

    # JWT authenticates /api/auth/me and /api/profile
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["id"] == data["user"]["id"]

    prof = client.get("/api/profile", headers=headers)
    assert prof.status_code == 200
    assert prof.json()["full_name"] == "Aditya Raj"
    assert prof.json()["diet"] == "jain"


def test_guest_profile_without_optional_fields_creates_isolated_users(
    client: TestClient,
) -> None:
    r1 = client.post(
        "/api/auth/guest-profile",
        json={"full_name": "Guest One", "diet": "veg"},
    )
    r2 = client.post(
        "/api/auth/guest-profile",
        json={"full_name": "Guest Two", "diet": "nonveg", "email": ""},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["user"]["id"] != r2.json()["user"]["id"]
    assert r1.json()["user"]["email"].endswith("@guest.twiggygenie.com")
    assert r1.json()["profile"]["default_budget"] == 500
    assert r1.json()["profile"]["city"] == "Bengaluru"


def test_guest_profile_rejects_duplicate_email_and_account_takeover(
    client: TestClient,
) -> None:
    # Existing registered account
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": "existing@example.com",
            "password": "StrongPassword123!",
            "full_name": "Original Owner",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 500,
        },
    )
    assert signup.status_code == 201

    # Attempt to create guest profile with the same email must fail with 409
    dup = client.post(
        "/api/auth/guest-profile",
        json={
            "full_name": "Imposter",
            "email": "EXISTING@example.com",
            "diet": "nonveg",
        },
    )
    assert dup.status_code == 409
    assert "already exists" in dup.json()["detail"].lower()


def test_guest_profile_rejects_frontend_supplied_user_id(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/guest-profile",
        json={
            "user_id": "00000000-0000-0000-0000-000000000001",
            "full_name": "Injected User",
            "diet": "veg",
        },
    )
    assert resp.status_code == 422


def test_guest_profile_jwt_works_with_ai_prompt_and_mcp_tools(
    client: TestClient,
    db_session,
    test_session_factory,
) -> None:
    resp = client.post(
        "/api/auth/guest-profile",
        json={
            "full_name": "Priya Nair",
            "diet": "eggetarian",
            "allergens": ["shellfish"],
            "default_budget": 450,
            "city": "Bengaluru",
            "address": "Indiranagar 100ft Rd",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    user_id = resp.json()["user"]["id"]

    # Verify AI Agent system prompt receives the saved profile preferences
    from uuid import UUID

    profile = get_user_profile(db_session, UUID(user_id))
    prompt = build_system_prompt(profile)
    assert "eggetarian" in prompt
    assert "shellfish" in prompt
    assert "₹450" in prompt
    assert "Bengaluru" in prompt
    assert "Indiranagar 100ft Rd" in prompt

    # Verify MCP server authenticates the issued JWT and exposes all 8 tools
    app = create_app(mcp_session_factory=test_session_factory)

    async def _run_mcp_check() -> tuple[int, dict]:
        async with app.router.lifespan_context(app):
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(
                transport=transport,
                base_url="http://testserver",
                headers={"Authorization": f"Bearer {token}"},
            ) as http_client:
                async with streamable_http_client(
                    "http://testserver/mcp",
                    http_client=http_client,
                ) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        tools = await session.list_tools()
                        cart_res = await session.call_tool("view_cart", {})
                        return len(tools.tools), cart_res.structured_content or {}

    tool_count, cart_payload = anyio.run(_run_mcp_check)
    assert tool_count == 8
    assert cart_payload.get("item_count") == 0
