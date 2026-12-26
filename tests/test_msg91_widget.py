from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mcp.auth import TwiggyJWTTokenVerifier
from app.models.user import User
from app.services.msg91_widget_service import (
    MSG91AccessTokenInvalidError,
    MSG91ProviderUnavailableError,
    _extract_verified_identifier,
)


def test_extract_verified_identifier_shapes() -> None:
    assert _extract_verified_identifier({"type": "success", "message": "919876543210"}) == "919876543210"
    assert (
        _extract_verified_identifier({"type": "success", "data": {"mobile": "919811122233"}})
        == "919811122233"
    )
    assert _extract_verified_identifier({"type": "error", "message": "Invalid token"}) is None


def test_msg91_widget_verify_new_user_existing_user_replay_mismatch_and_mcp(
    client: TestClient,
    db_session: Session,
    test_session_factory,
) -> None:
    class MockMSG91Verifier:
        def __init__(self, verified_mobile: str) -> None:
            self._verified_mobile = verified_mobile

        def verify_access_token(self, access_token: str) -> str:
            if access_token == "expired_or_invalid_token_12345":
                raise MSG91AccessTokenInvalidError("Token expired or invalid.")
            if access_token == "upstream_down_token_12345":
                raise MSG91ProviderUnavailableError("MSG91 unavailable.")
            return self._verified_mobile

    # 1. Phone mismatch rejected (never trust frontend phone number!)
    client.app.state.msg91_verifier_factory = lambda: MockMSG91Verifier("919999988888")
    try:
        mismatch = client.post(
            "/api/auth/otp/msg91/verify",
            json={
                "phone_number": "+919876543210",
                "access_token": "valid_msg91_token_for_other_phone_123",
            },
        )
        assert mismatch.status_code == 400
        assert "does not match" in mismatch.json()["detail"].lower()

        # 2. Invalid/expired MSG91 access token rejected
        expired = client.post(
            "/api/auth/otp/msg91/verify",
            json={
                "phone_number": "+919999988888",
                "access_token": "expired_or_invalid_token_12345",
            },
        )
        assert expired.status_code == 400

        # 3. Upstream MSG91 outage -> 503
        outage = client.post(
            "/api/auth/otp/msg91/verify",
            json={
                "phone_number": "+919999988888",
                "access_token": "upstream_down_token_12345",
            },
        )
        assert outage.status_code == 503

        # 4. Valid verification -> creates new user & issues Twiggy JWT
        first = client.post(
            "/api/auth/otp/msg91/verify",
            json={
                "phone_number": "+919999988888",
                "access_token": "msg91_valid_jwt_token_run_1",
            },
        )
        assert first.status_code == 200
        f_data = first.json()
        assert f_data["is_new_user"] is True
        assert f_data["profile_completed"] is False
        assert f_data["user"]["phone_number"] == "+919999988888"
        assert f_data["user"]["is_phone_verified"] is True
        twiggy_jwt = f_data["access_token"]

        # 5. Replay of exact same MSG91 access token is rejected (400)
        replay = client.post(
            "/api/auth/otp/msg91/verify",
            json={
                "phone_number": "+919999988888",
                "access_token": "msg91_valid_jwt_token_run_1",
            },
        )
        assert replay.status_code == 400
        assert "already been used" in replay.json()["detail"].lower()

        # 6. Issued Twiggy JWT authenticates cleanly against MCP TwiggyJWTTokenVerifier
        verifier = TwiggyJWTTokenVerifier(session_factory=test_session_factory)
        mcp_token = asyncio.run(verifier.verify_token(twiggy_jwt))
        assert mcp_token is not None
        assert mcp_token.subject == f_data["user"]["id"]

        # 7. Complete profile, then re-login with fresh MSG91 token -> existing user
        comp = client.post(
            "/api/profile/complete",
            headers={"Authorization": f"Bearer {twiggy_jwt}"},
            json={
                "full_name": "Rohan Kapoor",
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": [],
                "default_budget": 500,
            },
        )
        assert comp.status_code == 200

        second = client.post(
            "/api/auth/otp/msg91/verify",
            json={
                "phone_number": "9999988888",
                "access_token": "msg91_valid_jwt_token_run_2",
            },
        )
        assert second.status_code == 200
        s_data = second.json()
        assert s_data["is_new_user"] is False
        assert s_data["profile_completed"] is True
        assert s_data["user"]["id"] == f_data["user"]["id"]

        # Strictly 1 user created (no duplicate accounts)
        count = db_session.execute(
            select(func.count(User.id)).where(User.phone_number == "+919999988888")
        ).scalar_one()
        assert count == 1
    finally:
        client.app.state.msg91_verifier_factory = None


def test_complete_otp_auth_lifecycle_orders_retention_and_live_mcp(
    test_session_factory,
    db_session: Session,
) -> None:
    """Full 12-point audit: JWT claims, order retention across re-login, protected APIs, and live /mcp."""
    import socket
    import threading
    import time
    from datetime import datetime, timedelta, timezone

    import httpx2
    import uvicorn
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from app.core.config import get_settings
    from app.core.security import decode_access_token
    from app.db.session import get_db
    from app.main import create_app
    from app.models.otp import OTPCode

    class AuditMSG91Verifier:
        def verify_access_token(self, access_token: str) -> str:
            if access_token.startswith("valid_audit_"):
                return "919844455566"
            raise MSG91AccessTokenInvalidError("Invalid or expired token.")

    get_settings.cache_clear()
    app = create_app(mcp_session_factory=test_session_factory)
    app.state.msg91_verifier_factory = lambda: AuditMSG91Verifier()

    def override_get_db():
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])

    base_url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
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
        raise RuntimeError("Audit server failed to start.")

    try:
        # Item 10: Unauthenticated requests rejected across all protected endpoints + /mcp
        for method, path in [
            ("GET", "/api/auth/me"),
            ("GET", "/api/profile"),
            ("POST", "/api/profile/complete"),
            ("GET", "/api/cart"),
            ("GET", "/api/orders"),
            ("POST", "/api/chat/stream"),
            ("POST", "/mcp"),
        ]:
            r = httpx2.request(method, f"{base_url}{path}", json={}, timeout=5.0)
            assert r.status_code == 401, f"Expected 401 for {method} {path}, got {r.status_code}"

        # Item 4: Failed verification NEVER issues a JWT
        bad = httpx2.post(
            f"{base_url}/api/auth/otp/msg91/verify",
            json={"phone_number": "+919844455566", "access_token": "invalid_token_xyz_123"},
            timeout=5.0,
        )
        assert bad.status_code == 400
        assert "access_token" not in bad.json()

        # Items 1, 2, 3, 5: Successful MSG91 verify -> inspect decoded JWT claims
        login1 = httpx2.post(
            f"{base_url}/api/auth/otp/msg91/verify",
            json={"phone_number": "+919844455566", "access_token": "valid_audit_token_1"},
            timeout=5.0,
        )
        assert login1.status_code == 200
        data1 = login1.json()
        assert data1["is_new_user"] is True
        assert data1["profile_completed"] is False
        jwt1 = data1["access_token"]

        claims = decode_access_token(jwt1)
        assert claims["sub"] == data1["user"]["id"]
        assert "exp" in claims and "iat" in claims

        headers1 = {"Authorization": f"Bearer {jwt1}"}

        # Item 6: Complete profile for new user
        comp = httpx2.post(
            f"{base_url}/api/profile/complete",
            headers=headers1,
            json={
                "full_name": "Audit User",
                "city": "Bengaluru",
                "address": "Koramangala",
                "diet": "veg",
                "allergens": ["peanut"],
                "default_budget": 600,
            },
            timeout=5.0,
        )
        assert comp.status_code == 200

        # Place a real order as this phone-OTP user
        assert (
            httpx2.post(
                f"{base_url}/api/cart/items",
                headers=headers1,
                json={"dish_id": "D0001", "quantity": 1},
                timeout=5.0,
            ).status_code
            == 200
        )
        order_resp = httpx2.post(f"{base_url}/api/orders", headers=headers1, json={}, timeout=5.0)
        assert order_resp.status_code == 201
        order_id = order_resp.json()["id"]

        # Item 7: Re-login as existing user -> retains profile AND order history
        login2 = httpx2.post(
            f"{base_url}/api/auth/otp/msg91/verify",
            json={"phone_number": "9844455566", "access_token": "valid_audit_token_2"},
            timeout=5.0,
        )
        assert login2.status_code == 200
        data2 = login2.json()
        assert data2["is_new_user"] is False
        assert data2["profile_completed"] is True
        assert data2["user"]["id"] == data1["user"]["id"]
        jwt2 = data2["access_token"]
        headers2 = {"Authorization": f"Bearer {jwt2}"}

        prof = httpx2.get(f"{base_url}/api/profile", headers=headers2, timeout=5.0)
        assert prof.status_code == 200 and prof.json()["full_name"] == "Audit User"

        orders = httpx2.get(f"{base_url}/api/orders", headers=headers2, timeout=5.0)
        assert orders.status_code == 200
        assert orders.json()["total"] == 1
        assert orders.json()["items"][0]["id"] == order_id

        # Item 11: Real Streamable HTTP /mcp protocol call using the phone-OTP JWT
        async def check_live_mcp() -> tuple[int, bool]:
            async with httpx2.AsyncClient(headers=headers2, timeout=15.0) as hc:
                async with streamable_http_client(
                    f"{base_url}/mcp", http_client=hc
                ) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        tools = await session.list_tools()
                        res = await session.call_tool("track_order", {"order_id": order_id})
                        return len(tools.tools), bool(getattr(res, "is_error", False))

        tool_count, track_is_err = asyncio.run(check_live_mcp())
        assert tool_count == 8
        assert track_is_err is False

        # Item 9 (MSG91 endpoint rate limit): flood recent rows -> 429
        now = datetime.now(timezone.utc)
        for i in range(10):
            db_session.add(
                OTPCode(
                    phone_number="+919844455566",
                    code_hash=f"msg91$flood_{i}",
                    expires_at=now + timedelta(minutes=5),
                    is_consumed=True,
                    created_at=now - timedelta(seconds=i + 1),
                )
            )
        db_session.commit()
        rl = httpx2.post(
            f"{base_url}/api/auth/otp/msg91/verify",
            json={"phone_number": "+919844455566", "access_token": "valid_audit_token_3"},
            timeout=5.0,
        )
        assert rl.status_code == 429

        # Item 12: /api/eval/token remains functional
        ev = httpx2.post(
            f"{base_url}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            timeout=5.0,
        )
        assert ev.status_code == 200 and "token" in ev.json()
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
