from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

_REDACTED_KEYS = {
    "password",
    "password_hash",
    "token",
    "access_token",
    "authorization",
    "api_key",
    "gemini_api_key",
    "groq_api_key",
    "jwt_secret_key",
    "secret",
}


def _sanitize_fields(fields: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in fields.items():
        if key.lower() in _REDACTED_KEYS:
            clean[key] = "[REDACTED]"
        elif isinstance(value, dict):
            clean[key] = _sanitize_fields(value)
        else:
            clean[key] = value
    return clean


def get_security_logger() -> logging.Logger:
    logger = logging.getLogger("twiggy.security")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def log_security_event(event: str, **fields: Any) -> None:
    """Emit a structured JSON security/guardrail event without ever logging secrets."""
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **_sanitize_fields(fields),
    }
    get_security_logger().info(json.dumps(payload, default=str))
