from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import log_security_event
from app.core.security import create_access_token
from app.models.otp import OTPCode
from app.models.user import User
from app.models.user_profile import UserProfile
from app.services.auth_service import InactiveUserError
from app.services.sms_provider import SMSProvider, get_sms_provider

_INDIAN_MOBILE_REGEX = re.compile(r"^[6-9]\d{9}$")


class InvalidPhoneNumberError(Exception):
    """Raised when the supplied phone number is not a valid Indian mobile number."""


class OTPCooldownError(Exception):
    """Raised when an OTP resend is attempted before the cooldown expires."""

    def __init__(self, message: str, retry_after_seconds: int) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class OTPRateLimitError(Exception):
    """Raised when too many OTP requests have been made for a phone number."""


class OTPInvalidError(Exception):
    """Raised when the OTP is missing, incorrect, or already consumed."""


class OTPExpiredError(Exception):
    """Raised when the OTP has expired."""


class OTPMaxAttemptsError(Exception):
    """Raised when the maximum number of OTP verification attempts is exceeded."""


def normalize_indian_phone(raw_phone: str) -> str:
    """Normalize and validate an Indian mobile number to E.164 (+91XXXXXXXXXX)."""
    if not isinstance(raw_phone, str):
        raise InvalidPhoneNumberError("Phone number must be a string.")

    cleaned = re.sub(r"[\s\-().]", "", raw_phone.strip())
    if cleaned.startswith("+91"):
        digits = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        digits = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        digits = cleaned[1:]
    else:
        digits = cleaned

    if not _INDIAN_MOBILE_REGEX.match(digits):
        raise InvalidPhoneNumberError(
            "Invalid Indian mobile number. Enter a valid 10-digit number starting with 6-9."
        )
    return f"+91{digits}"


def _hash_otp(otp: str) -> str:
    settings = get_settings()
    salt = secrets.token_hex(16)
    digest = hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        f"{salt}:{otp}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{salt}${digest}"


def _verify_otp_hash(otp: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt, expected_digest = stored_hash.split("$", 1)
    settings = get_settings()
    actual_digest = hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        f"{salt}:{otp}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(actual_digest, expected_digest)


def _generate_six_digit_otp() -> str:
    return f"{secrets.randbelow(900000) + 100000}"


def request_otp(
    db: Session,
    raw_phone: str,
    *,
    sms_provider: SMSProvider | None = None,
) -> dict[str, Any]:
    """Validate phone, enforce cooldown/rate-limit, store hashed OTP, and dispatch SMS."""
    phone = normalize_indian_phone(raw_phone)
    settings = get_settings()
    now = datetime.now(timezone.utc)

    # 1. Enforce request rate limiting within rolling window
    window_start = now - timedelta(minutes=settings.OTP_RATE_LIMIT_WINDOW_MINUTES)
    recent_count = int(
        db.execute(
            select(func.count(OTPCode.id)).where(
                OTPCode.phone_number == phone,
                OTPCode.created_at >= window_start,
            )
        ).scalar_one()
    )
    if recent_count >= settings.OTP_RATE_LIMIT_MAX_REQUESTS:
        log_security_event("otp_rate_limited", phone_last4=phone[-4:])
        raise OTPRateLimitError(
            f"Too many OTP requests. Please wait {settings.OTP_RATE_LIMIT_WINDOW_MINUTES} minutes before trying again."
        )

    # 2. Enforce resend cooldown against most recent OTP
    if settings.OTP_RESEND_COOLDOWN_SECONDS > 0:
        latest = db.execute(
            select(OTPCode)
            .where(OTPCode.phone_number == phone)
            .order_by(OTPCode.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest is not None:
            created_at = latest.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            elapsed = (now - created_at).total_seconds()
            if elapsed < settings.OTP_RESEND_COOLDOWN_SECONDS:
                retry_after = max(1, int(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed))
                raise OTPCooldownError(
                    f"Please wait {retry_after} seconds before requesting another OTP.",
                    retry_after_seconds=retry_after,
                )

    # 3. Generate OTP and dispatch through SMS provider before committing
    otp_code = _generate_six_digit_otp()
    provider = sms_provider if sms_provider is not None else get_sms_provider()
    provider.send_otp(phone, otp_code)

    # 4. Invalidate any prior unconsumed OTPs for this phone number
    prior_unconsumed = list(
        db.execute(
            select(OTPCode).where(
                OTPCode.phone_number == phone,
                OTPCode.is_consumed.is_(False),
            )
        )
        .scalars()
        .all()
    )
    for old in prior_unconsumed:
        old.is_consumed = True
        old.consumed_at = now

    expires_at = now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)
    otp_record = OTPCode(
        phone_number=phone,
        code_hash=_hash_otp(otp_code),
        expires_at=expires_at,
        attempt_count=0,
        is_consumed=False,
        created_at=now,
    )
    db.add(otp_record)
    db.commit()

    response: dict[str, Any] = {
        "phone_number": phone,
        "message": "OTP sent successfully.",
        "expires_in_seconds": settings.OTP_EXPIRE_MINUTES * 60,
        "resend_cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
    }
    # Development convenience ONLY — never exposed in production.
    if (
        settings.APP_ENV.strip().lower() == "development"
        and settings.SMS_PROVIDER.strip().lower() == "dev"
        and settings.OTP_DEV_EXPOSE_CODE
    ):
        response["dev_otp"] = otp_code

    return response


def verify_otp(
    db: Session,
    raw_phone: str,
    otp: str,
) -> tuple[User, str, bool, bool]:
    """Verify OTP atomically, consume it, authenticate or register user, and return JWT."""
    phone = normalize_indian_phone(raw_phone)
    cleaned_otp = otp.strip()
    if not re.match(r"^\d{6}$", cleaned_otp):
        raise OTPInvalidError("OTP must be a 6-digit numeric code.")

    settings = get_settings()
    now = datetime.now(timezone.utc)

    # Lock latest unconsumed OTP row to prevent replay and concurrent races
    stmt = (
        select(OTPCode)
        .where(
            OTPCode.phone_number == phone,
            OTPCode.is_consumed.is_(False),
        )
        .order_by(OTPCode.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    record = db.execute(stmt).scalar_one_or_none()
    if record is None:
        raise OTPInvalidError("Invalid or already used OTP. Please request a new OTP.")

    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        record.is_consumed = True
        record.consumed_at = now
        db.commit()
        raise OTPExpiredError("OTP has expired. Please request a new OTP.")

    if record.attempt_count >= settings.OTP_MAX_ATTEMPTS:
        record.is_consumed = True
        record.consumed_at = now
        db.commit()
        raise OTPMaxAttemptsError(
            "Maximum verification attempts exceeded. Please request a new OTP."
        )

    if not _verify_otp_hash(cleaned_otp, record.code_hash):
        record.attempt_count += 1
        remaining = max(0, settings.OTP_MAX_ATTEMPTS - record.attempt_count)
        if remaining == 0:
            record.is_consumed = True
            record.consumed_at = now
        db.commit()
        log_security_event(
            "otp_verification_failed",
            phone_last4=phone[-4:],
            attempt_count=record.attempt_count,
        )
        raise OTPInvalidError(
            f"Incorrect OTP. {remaining} attempt(s) remaining."
            if remaining > 0
            else "Maximum verification attempts exceeded. Please request a new OTP."
        )

    # Consume OTP atomically
    record.is_consumed = True
    record.consumed_at = now

    user = db.execute(
        select(User).where(User.phone_number == phone)
    ).scalar_one_or_none()

    if user is None:
        user = User(
            phone_number=phone,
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

    access_token = create_access_token(user.id)
    return user, access_token, is_new_user, profile_completed
