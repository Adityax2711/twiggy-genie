from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

import httpx2
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import log_security_event
from app.core.security import create_access_token
from app.models.otp import OTPCode
from app.models.user import User
from app.models.user_profile import UserProfile
from app.services.auth_service import InactiveUserError
from app.services.otp_service import (
    InvalidPhoneNumberError,
    OTPRateLimitError,
    normalize_indian_phone,
)


class MSG91WidgetError(Exception):
    """Base error for MSG91 OTP Widget access-token verification."""


class MSG91WidgetConfigError(MSG91WidgetError):
    """Raised when MSG91_AUTH_KEY is missing in backend environment variables."""


class MSG91AccessTokenInvalidError(MSG91WidgetError):
    """Raised when MSG91 rejects the access token or the verified phone mismatches."""


class MSG91TokenReplayError(MSG91WidgetError):
    """Raised when an already-consumed MSG91 access token is replayed."""


class MSG91ProviderUnavailableError(MSG91WidgetError):
    """Raised when the MSG91 verifyAccessToken endpoint cannot be reached."""


class MSG91TokenVerifier(Protocol):
    """Protocol for verifying an MSG91 widget access token server-side."""

    def verify_access_token(self, access_token: str) -> str:
        """Return the MSG91-verified phone number string, or raise MSG91WidgetError."""
        ...


def _extract_verified_identifier(payload: Any) -> str | None:
    """Extract the verified mobile/identifier string from MSG91 verifyAccessToken JSON."""
    if not isinstance(payload, dict):
        return None

    status_type = str(payload.get("type", "")).strip().lower()
    if status_type and status_type != "success":
        return None

    # Common MSG91 verifyAccessToken response shapes:
    # 1. {"type": "success", "message": "919876543210"}
    # 2. {"type": "success", "data": {"mobile": "919876543210"}}
    # 3. {"type": "success", "mobile": "919876543210"}
    data_obj = payload.get("data")
    if isinstance(data_obj, dict):
        for key in ("mobile", "identifier", "phone", "phone_number"):
            val = data_obj.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()

    for key in ("mobile", "identifier", "phone", "phone_number", "message"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            # Ensure message looks like a phone number (contains at least 10 digits)
            digits = "".join(ch for ch in val if ch.isdigit())
            if len(digits) >= 10:
                return val.strip()

    return None


class OfficialMSG91TokenVerifier:
    """Calls MSG91's official server-side verifyAccessToken API over HTTPS."""

    VERIFY_URL = "https://control.msg91.com/api/v5/widget/verifyAccessToken"

    def __init__(
        self,
        *,
        auth_key: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        settings = get_settings()
        self._auth_key = auth_key if auth_key is not None else settings.MSG91_AUTH_KEY
        self._timeout = timeout_seconds
        if not self._auth_key or not self._auth_key.strip():
            raise MSG91WidgetConfigError(
                "MSG91_AUTH_KEY is not configured in backend environment variables."
            )

    def verify_access_token(self, access_token: str) -> str:
        if not access_token or not access_token.strip():
            raise MSG91AccessTokenInvalidError("Missing MSG91 access token.")

        try:
            resp = httpx2.post(
                self.VERIFY_URL,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "authkey": self._auth_key.strip(),
                },
                json={
                    "authkey": self._auth_key.strip(),
                    "access-token": access_token.strip(),
                },
                timeout=self._timeout,
            )
        except Exception as exc:
            log_security_event(
                "msg91_verify_network_error",
                error_type=type(exc).__name__,
            )
            raise MSG91ProviderUnavailableError(
                "Unable to verify OTP with MSG91 right now. Please try again."
            ) from exc

        if resp.status_code >= 500:
            log_security_event("msg91_verify_upstream_5xx", status_code=resp.status_code)
            raise MSG91ProviderUnavailableError(
                "MSG91 verification service is temporarily unavailable."
            )

        try:
            body = resp.json()
        except Exception as exc:
            raise MSG91AccessTokenInvalidError(
                "Invalid response received from MSG91 verification service."
            ) from exc

        if resp.status_code >= 400:
            log_security_event("msg91_verify_rejected", status_code=resp.status_code)
            raise MSG91AccessTokenInvalidError(
                "OTP access token is invalid or expired. Please verify your OTP again."
            )

        verified_identifier = _extract_verified_identifier(body)
        if not verified_identifier:
            log_security_event("msg91_verify_missing_identifier")
            raise MSG91AccessTokenInvalidError(
                "OTP access token could not be verified. Please request a new OTP."
            )
        return verified_identifier


def _hash_widget_token(access_token: str) -> str:
    settings = get_settings()
    digest = hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        f"msg91-widget:{access_token.strip()}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"msg91${digest}"


def verify_msg91_widget_login(
    db: Session,
    *,
    raw_phone: str,
    access_token: str,
    verifier: MSG91TokenVerifier | None = None,
) -> tuple[User, str, bool, bool]:
    """Verify MSG91 widget access token server-side, prevent replay, and issue Twiggy JWT."""
    requested_phone = normalize_indian_phone(raw_phone)
    cleaned_token = access_token.strip()
    if len(cleaned_token) < 10:
        raise MSG91AccessTokenInvalidError("Invalid MSG91 access token.")

    settings = get_settings()
    now = datetime.now(timezone.utc)

    # 1. Rate-limit verification attempts per phone number
    window_start = now - timedelta(minutes=settings.OTP_RATE_LIMIT_WINDOW_MINUTES)
    recent_attempts = int(
        db.execute(
            select(func.count(OTPCode.id)).where(
                OTPCode.phone_number == requested_phone,
                OTPCode.created_at >= window_start,
            )
        ).scalar_one()
    )
    if recent_attempts >= settings.OTP_RATE_LIMIT_MAX_REQUESTS * 2:
        log_security_event("msg91_verify_rate_limited", phone_last4=requested_phone[-4:])
        raise OTPRateLimitError(
            "Too many verification attempts. Please wait a few minutes before trying again."
        )

    # 2. Replay protection — reject if this MSG91 access token was already consumed
    token_hash = _hash_widget_token(cleaned_token)
    existing_token = db.execute(
        select(OTPCode).where(OTPCode.code_hash == token_hash).with_for_update()
    ).scalar_one_or_none()
    if existing_token is not None:
        log_security_event("msg91_token_replay_blocked", phone_last4=requested_phone[-4:])
        raise MSG91TokenReplayError(
            "This OTP verification token has already been used. Please request a new OTP."
        )

    # 3. Server-side verification with MSG91 verifyAccessToken API
    active_verifier = verifier if verifier is not None else OfficialMSG91TokenVerifier()
    raw_verified_phone = active_verifier.verify_access_token(cleaned_token)

    try:
        verified_phone = normalize_indian_phone(raw_verified_phone)
    except InvalidPhoneNumberError as exc:
        raise MSG91AccessTokenInvalidError(
            "MSG91 verified identifier is not a valid Indian mobile number."
        ) from exc

    # 4. Never trust frontend phone number — must strictly match MSG91-verified phone
    if verified_phone != requested_phone:
        log_security_event(
            "msg91_phone_mismatch_blocked",
            requested_last4=requested_phone[-4:],
            verified_last4=verified_phone[-4:],
        )
        raise MSG91AccessTokenInvalidError(
            "Verified phone number does not match the requested phone number."
        )

    # 5. Record consumed token hash + find/create user atomically
    db.add(
        OTPCode(
            phone_number=verified_phone,
            code_hash=token_hash,
            expires_at=now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
            attempt_count=1,
            is_consumed=True,
            consumed_at=now,
            created_at=now,
        )
    )

    user = db.execute(
        select(User).where(User.phone_number == verified_phone)
    ).scalar_one_or_none()

    if user is None:
        user = User(
            phone_number=verified_phone,
            is_phone_verified=True,
            is_active=True,
        )
        db.add(user)
        db.flush()
        is_new_user = True
    else:
        if not user.is_active:
            db.rollback()
            raise InactiveUserError("User account is inactive.")
        user.is_phone_verified = True
        is_new_user = False

    db.commit()
    db.refresh(user)

    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user.id)
    ).scalar_one_or_none()
    profile_completed = profile is not None

    jwt_token = create_access_token(user.id)
    log_security_event(
        "msg91_widget_login_succeeded",
        user_id=str(user.id),
        is_new_user=is_new_user,
    )
    return user, jwt_token, is_new_user, profile_completed
