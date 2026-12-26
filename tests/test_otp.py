from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.mcp.auth import TwiggyJWTTokenVerifier
from app.models.otp import OTPCode
from app.models.user import User
from app.services.sms_provider import (
    SMSDeliveryError,
    SMSProviderConfigError,
    get_sms_provider,
)


def test_valid_otp_request_and_invalid_phone_rejection(
    client: TestClient,
    db_session: Session,
) -> None:
    # Invalid Indian mobile numbers rejected with 422
    for bad_phone in ["1234567890", "5123456789", "98765", "+441234567890"]:
        resp = client.post("/api/auth/otp/request", json={"phone_number": bad_phone})
        assert resp.status_code == 422

    # Valid Indian mobile number normalized to +91XXXXXXXXXX and hashed in DB
    ok = client.post("/api/auth/otp/request", json={"phone_number": "98765 43210"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["phone_number"] == "+919876543210"
    assert body["expires_in_seconds"] == 300
    assert body["dev_otp"] and len(body["dev_otp"]) == 6

    record = db_session.execute(
        select(OTPCode).where(OTPCode.phone_number == "+919876543210")
    ).scalar_one()
    assert record.code_hash != body["dev_otp"]
    assert "$" in record.code_hash
    assert record.is_consumed is False


def test_otp_verify_new_user_onboarding_existing_login_and_mcp_compat(
    client: TestClient,
    db_session: Session,
    test_session_factory,
) -> None:
    # 1. Request OTP for new Indian number
    req = client.post("/api/auth/otp/request", json={"phone_number": "+919811122233"})
    assert req.status_code == 200
    otp = req.json()["dev_otp"]

    # 2. Incorrect OTP rejected and increments attempt_count
    wrong = client.post(
        "/api/auth/otp/verify",
        json={"phone_number": "9811122233", "otp": "000000"},
    )
    assert wrong.status_code == 400
    otp_row = db_session.execute(
        select(OTPCode).where(OTPCode.phone_number == "+919811122233")
    ).scalar_one()
    assert otp_row.attempt_count == 1

    # 3. Correct OTP verifies, registers new user, returns JWT + profile_completed=False
    verified = client.post(
        "/api/auth/otp/verify",
        json={"phone_number": "9811122233", "otp": otp},
    )
    assert verified.status_code == 200
    v_data = verified.json()
    assert v_data["is_new_user"] is True
    assert v_data["profile_completed"] is False
    assert v_data["user"]["phone_number"] == "+919811122233"
    assert v_data["user"]["is_phone_verified"] is True
    token = v_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 4. Replay of same OTP is rejected
    replay = client.post(
        "/api/auth/otp/verify",
        json={"phone_number": "9811122233", "otp": otp},
    )
    assert replay.status_code == 400

    # 5. JWT works on /api/auth/me AND MCP TwiggyJWTTokenVerifier
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["phone_number"] == "+919811122233"

    verifier = TwiggyJWTTokenVerifier(session_factory=test_session_factory)
    mcp_token = asyncio.run(verifier.verify_token(token))
    assert mcp_token is not None
    assert mcp_token.subject == v_data["user"]["id"]

    # 6. Complete onboarding profile without creating duplicate user
    completed = client.post(
        "/api/profile/complete",
        headers=headers,
        json={
            "full_name": "Priya Verma",
            "email": "priya.otp@example.com",
            "city": "Bengaluru",
            "address": "Indiranagar",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 600,
        },
    )
    assert completed.status_code == 200
    assert completed.json()["full_name"] == "Priya Verma"
    assert completed.json()["diet"] == "veg"

    # 7. Existing user logs in again via OTP (backdate prior OTP past cooldown)
    otp_row.created_at = datetime.now(timezone.utc) - timedelta(seconds=60)
    db_session.commit()

    req2 = client.post("/api/auth/otp/request", json={"phone_number": "09811122233"})
    assert req2.status_code == 200
    verified2 = client.post(
        "/api/auth/otp/verify",
        json={"phone_number": "+919811122233", "otp": req2.json()["dev_otp"]},
    )
    assert verified2.status_code == 200
    v2 = verified2.json()
    assert v2["is_new_user"] is False
    assert v2["profile_completed"] is True
    assert v2["user"]["id"] == v_data["user"]["id"]

    # Ensure strictly 1 user exists for this phone number (no duplicates)
    user_count = db_session.execute(
        select(func.count(User.id)).where(User.phone_number == "+919811122233")
    ).scalar_one()
    assert user_count == 1

    # 8. Evaluator token endpoint remains completely functional
    eval_resp = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": [], "city": "Mumbai", "budget": 500},
    )
    assert eval_resp.status_code == 200
    assert "token" in eval_resp.json()


def test_otp_expiry_cooldown_and_rate_limiting(
    client: TestClient,
    db_session: Session,
) -> None:
    phone = "+919822233344"

    # 1. Request OTP
    r1 = client.post("/api/auth/otp/request", json={"phone_number": phone})
    assert r1.status_code == 200
    otp1 = r1.json()["dev_otp"]

    # 2. Immediate resend blocked by cooldown (429 + Retry-After)
    cooldown_resp = client.post("/api/auth/otp/request", json={"phone_number": phone})
    assert cooldown_resp.status_code == 429
    assert "retry-after" in cooldown_resp.headers

    # 3. Expire OTP in DB -> verify rejected
    row = db_session.execute(
        select(OTPCode).where(OTPCode.phone_number == phone)
    ).scalar_one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.commit()

    expired_resp = client.post(
        "/api/auth/otp/verify",
        json={"phone_number": phone, "otp": otp1},
    )
    assert expired_resp.status_code == 400
    assert "expired" in expired_resp.json()["detail"].lower()

    # 4. Rate limit: insert 5 recent OTP rows within 15-min window -> next request gets 429
    now = datetime.now(timezone.utc)
    row.created_at = now - timedelta(minutes=2)
    for i in range(4):
        db_session.add(
            OTPCode(
                phone_number=phone,
                code_hash="salt$deadbeef",
                expires_at=now + timedelta(minutes=5),
                is_consumed=True,
                created_at=now - timedelta(minutes=3 + i),
            )
        )
    db_session.commit()

    rl_resp = client.post("/api/auth/otp/request", json={"phone_number": phone})
    assert rl_resp.status_code == 429
    assert "too many" in rl_resp.json()["detail"].lower()


def test_sms_provider_failure_and_production_dev_mode_blocked(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FailingSMSProvider:
        def send_otp(self, phone_number: str, otp: str) -> None:
            raise SMSDeliveryError("Upstream SMS gateway timeout")

    client.app.state.sms_provider_factory = lambda: FailingSMSProvider()
    try:
        resp = client.post("/api/auth/otp/request", json={"phone_number": "9833344455"})
        assert resp.status_code == 503
        assert "sms" in resp.json()["detail"].lower()
    finally:
        client.app.state.sms_provider_factory = None

    # Dev SMS provider MUST be refused when APP_ENV=production
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SMS_PROVIDER", "dev")
    get_settings.cache_clear()
    try:
        with pytest.raises(SMSProviderConfigError):
            get_sms_provider()
    finally:
        monkeypatch.delenv("APP_ENV", raising=False)
        monkeypatch.delenv("SMS_PROVIDER", raising=False)
        get_settings.cache_clear()
