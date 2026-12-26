from __future__ import annotations

from typing import Protocol

import httpx2

from app.core.config import get_settings
from app.core.logging import log_security_event


class SMSProviderError(Exception):
    """Base error for SMS provider configuration or delivery failures."""


class SMSProviderConfigError(SMSProviderError):
    """Raised when SMS provider configuration is invalid or unsafe for the environment."""


class SMSDeliveryError(SMSProviderError):
    """Raised when sending an OTP SMS fails at the provider."""


class SMSProvider(Protocol):
    """Swappable SMS provider interface for OTP delivery."""

    def send_otp(self, phone_number: str, otp: str) -> None: ...


def _mask_phone(phone_number: str) -> str:
    if len(phone_number) <= 4:
        return "****"
    return f"{phone_number[:3]}******{phone_number[-4:]}"


class DevSMSProvider:
    """Local development SMS provider — strictly blocked in production."""

    def __init__(self) -> None:
        settings = get_settings()
        if settings.APP_ENV.strip().lower() == "production":
            raise SMSProviderConfigError(
                "Development SMS provider cannot be enabled when APP_ENV=production."
            )

    def send_otp(self, phone_number: str, otp: str) -> None:
        # Never log raw OTP codes even in development logs.
        log_security_event(
            "otp_dispatched_dev_mode",
            phone_masked=_mask_phone(phone_number),
            provider="dev",
        )


class MSG91SMSProvider:
    """MSG91 India OTP delivery provider (https://control.msg91.com/api/v5/otp)."""

    API_URL = "https://control.msg91.com/api/v5/otp"

    def __init__(
        self,
        *,
        auth_key: str | None = None,
        template_id: str | None = None,
        sender_id: str | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        settings = get_settings()
        self._auth_key = auth_key or settings.MSG91_AUTH_KEY
        self._template_id = template_id or settings.MSG91_TEMPLATE_ID
        self._sender_id = sender_id or settings.MSG91_SENDER_ID
        self._timeout = timeout_seconds

        if not self._auth_key or not self._template_id:
            raise SMSProviderConfigError(
                "MSG91_AUTH_KEY and MSG91_TEMPLATE_ID must be configured when SMS_PROVIDER=msg91."
            )

    def send_otp(self, phone_number: str, otp: str) -> None:
        mobile = phone_number.lstrip("+")
        payload = {
            "template_id": self._template_id,
            "mobile": mobile,
            "otp": otp,
        }
        if self._sender_id:
            payload["sender"] = self._sender_id

        try:
            resp = httpx2.post(
                self.API_URL,
                headers={
                    "authkey": self._auth_key,
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=self._timeout,
            )
            if resp.status_code >= 400:
                log_security_event(
                    "sms_delivery_failed",
                    provider="msg91",
                    status_code=resp.status_code,
                    phone_masked=_mask_phone(phone_number),
                )
                raise SMSDeliveryError(
                    "Unable to deliver OTP SMS right now. Please try again shortly."
                )
        except SMSDeliveryError:
            raise
        except Exception as exc:
            log_security_event(
                "sms_delivery_error",
                provider="msg91",
                error_type=type(exc).__name__,
                phone_masked=_mask_phone(phone_number),
            )
            raise SMSDeliveryError(
                "Unable to deliver OTP SMS right now. Please try again shortly."
            ) from exc


def get_sms_provider() -> SMSProvider:
    settings = get_settings()
    provider_name = settings.SMS_PROVIDER.strip().lower()
    env_name = settings.APP_ENV.strip().lower()

    if provider_name == "dev":
        if env_name == "production":
            raise SMSProviderConfigError(
                "SMS_PROVIDER=dev is forbidden in production. Configure SMS_PROVIDER=msg91."
            )
        return DevSMSProvider()

    if provider_name == "msg91":
        return MSG91SMSProvider()

    raise SMSProviderConfigError(f"Unsupported SMS_PROVIDER '{settings.SMS_PROVIDER}'.")
