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
