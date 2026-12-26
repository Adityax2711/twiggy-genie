from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from sqlalchemy.orm import Session

from app.core.security import TokenDecodeError, decode_access_token
from app.db import session as db_session_module
from app.services.auth_service import get_user_by_id


class MCPAuthenticationError(Exception):
    """Raised when an MCP tool call lacks a valid authenticated user context."""


class TwiggyJWTTokenVerifier(TokenVerifier):
    """Verifies Module 1 JWT Bearer tokens (including /api/eval/token) for MCP requests."""

    def __init__(
        self,
        session_factory: Callable[[], Session] | None = None,
    ) -> None:
        self._session_factory = session_factory

    def _open_session(self) -> Session:
        factory = self._session_factory or db_session_module.SessionLocal
        return factory()

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token or not token.strip():
            return None

        try:
            payload = decode_access_token(token.strip())
            user_id = UUID(str(payload["sub"]))
        except (TokenDecodeError, ValueError, KeyError):
            return None

        db = self._open_session()
        try:
            user = get_user_by_id(db, user_id)
            if user is None or not user.is_active:
                return None

            exp_claim = payload.get("exp")
            expires_at = int(exp_claim) if exp_claim is not None else None
            return AccessToken(
                token=token.strip(),
                client_id=str(user.id),
                subject=str(user.id),
                scopes=["twiggy:user"],
                expires_at=expires_at,
                claims={
                    "email": user.email,
                    "phone_number": user.phone_number,
                },
            )
        finally:
            db.close()


def get_authenticated_user_id() -> UUID:
    """Return the authenticated user's UUID from the verified MCP Bearer token."""
    access_token = get_access_token()
    if access_token is None or not access_token.subject:
        raise MCPAuthenticationError("Authentication required.")
    try:
        return UUID(access_token.subject)
    except ValueError as exc:
        raise MCPAuthenticationError("Invalid authenticated user identifier.") from exc
