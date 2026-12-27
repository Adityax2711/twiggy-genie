from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import get_settings


class MCPClientError(Exception):
    """Safe, user-facing error raised when communicating with the MCP server fails."""


@dataclass(frozen=True)
class MCPToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class MCPToolCallResult:
    tool_name: str
    is_error: bool
    content: Any


def _sanitize_json_schema_for_gemini(schema: Any) -> dict[str, Any]:
    """Convert an MCP tool JSON Schema into a Gemini-compatible parameter schema."""
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}

    # Handle Pydantic v2 Optional fields represented as anyOf: [{type: X}, {type: "null"}]
    if "anyOf" in schema and isinstance(schema["anyOf"], list):
        non_null = [
            branch
            for branch in schema["anyOf"]
            if isinstance(branch, dict) and branch.get("type") != "null"
        ]
        if non_null:
            merged = dict(non_null[0])
            if "description" in schema and "description" not in merged:
                merged["description"] = schema["description"]
            cleaned = _sanitize_json_schema_for_gemini(merged)
            cleaned["nullable"] = True
            return cleaned

    allowed_keys = {
        "type",
        "description",
        "enum",
        "items",
        "properties",
        "required",
        "nullable",
        "minimum",
        "maximum",
        "minLength",
        "maxLength",
    }
    cleaned: dict[str, Any] = {}
    for key, value in schema.items():
        if key not in allowed_keys:
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned["properties"] = {
                prop_name: _sanitize_json_schema_for_gemini(prop_schema)
                for prop_name, prop_schema in value.items()
            }
        elif key == "items" and isinstance(value, dict):
            cleaned["items"] = _sanitize_json_schema_for_gemini(value)
        else:
            cleaned[key] = value

    if "type" not in cleaned and "properties" in cleaned:
        cleaned["type"] = "object"
    return cleaned


def mcp_tools_to_gemini_declarations(tools: list[MCPToolSpec]) -> list[dict[str, Any]]:
    """Dynamically convert discovered MCP tools into Gemini function declaration dicts."""
    declarations: list[dict[str, Any]] = []
    for tool in tools:
        params = _sanitize_json_schema_for_gemini(tool.input_schema)
        if params.get("type") != "object":
            params = {"type": "object", "properties": {}}
        declarations.append(
            {
                "name": tool.name,
                "description": tool.description or f"Execute MCP tool {tool.name}",
                "parameters": params,
            }
        )
    return declarations


def _parse_mcp_call_result(tool_name: str, result: Any) -> MCPToolCallResult:
    is_err = bool(getattr(result, "is_error", getattr(result, "isError", False)))
    if is_err:
        text_parts = [
            getattr(block, "text", str(block)) for block in (result.content or [])
        ]
        message = " ".join(part for part in text_parts if part).strip()
        return MCPToolCallResult(
            tool_name=tool_name,
            is_error=True,
            content={"error": message or "Tool execution failed."},
        )

    structured = getattr(
        result,
        "structured_content",
        getattr(result, "structuredContent", None),
    )
    if structured is not None:
        return MCPToolCallResult(
            tool_name=tool_name,
            is_error=False,
            content=structured,
        )

    text_parts = [getattr(block, "text", "") for block in (result.content or [])]
    raw = "\n".join(text_parts).strip()
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        parsed = {"text": raw}
    return MCPToolCallResult(tool_name=tool_name, is_error=False, content=parsed)


def resolve_mcp_server_url(explicit_url: str | None = None) -> str:
    """Resolve the MCP endpoint URL: explicit URL -> Vercel deployment URL -> config."""
    if explicit_url:
        return explicit_url
    bound_base = os.environ.get("TWIGGY_API_INTERNAL_URL", "").strip()
    if bound_base:
        return f"{bound_base.rstrip('/')}/mcp"
    vercel_url = os.environ.get("VERCEL_URL", "").strip()
    if vercel_url:
        base = (
            vercel_url
            if vercel_url.startswith(("http://", "https://"))
            else f"https://{vercel_url}"
        )
        return f"{base.rstrip('/')}/mcp"
    return get_settings().MCP_SERVER_URL


class TwiggyMCPClient:
    """Streamable HTTP MCP client bound to a single authenticated user's Bearer token."""

    def __init__(
        self,
        bearer_token: str,
        *,
        mcp_url: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        settings = get_settings()
        self.bearer_token = bearer_token
        self._explicit_mcp_url = mcp_url
        self.mcp_url = resolve_mcp_server_url(mcp_url)
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.MCP_REQUEST_TIMEOUT_SECONDS
        )
        self._session: ClientSession | None = None

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[TwiggyMCPClient]:
        headers = {"Authorization": f"Bearer {self.bearer_token}"}
        yielded = False
        try:
            # On Vercel Serverless, stateful Streamable HTTP MCP sessions cannot reliably
            # span multiple serverless instances over external HTTPS. Connect via the real
            # MCP Streamable HTTP protocol + JWT auth over in-process ASGI transport instead.
            if os.environ.get("VERCEL") and not self._explicit_mcp_url:
                from app.main import create_app

                in_process_app = create_app()
                async with in_process_app.router.lifespan_context(in_process_app):
                    transport = httpx2.ASGITransport(app=in_process_app)
                    async with httpx2.AsyncClient(
                        transport=transport,
                        base_url="http://twiggy.internal",
                        headers=headers,
                        timeout=self.timeout_seconds,
                    ) as http_client:
                        async with streamable_http_client(
                            "http://twiggy.internal/mcp",
                            http_client=http_client,
                        ) as (read_stream, write_stream):
                            async with ClientSession(read_stream, write_stream) as session:
                                await session.initialize()
                                self._session = session
                                yielded = True
                                try:
                                    yield self
                                finally:
                                    self._session = None
                return

            async with httpx2.AsyncClient(
                headers=headers,
                timeout=self.timeout_seconds,
            ) as http_client:
                async with streamable_http_client(
                    self.mcp_url,
                    http_client=http_client,
                ) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        self._session = session
                        yielded = True
                        try:
                            yield self
                        finally:
                            self._session = None
        except MCPClientError:
            raise
        except Exception as exc:
            if yielded:
                raise
            raise MCPClientError(
                "Unable to connect to the Twiggy MCP server. Please try again."
            ) from exc

    async def discover_tools(self) -> list[MCPToolSpec]:
        if self._session is None:
            raise MCPClientError("MCP client session is not connected.")
        try:
            response = await self._session.list_tools()
        except Exception as exc:
            raise MCPClientError("Failed to discover tools from MCP server.") from exc

        specs: list[MCPToolSpec] = []
        for tool in response.tools:
            input_schema = getattr(
                tool,
                "input_schema",
                getattr(tool, "inputSchema", {"type": "object", "properties": {}}),
            )
            specs.append(
                MCPToolSpec(
                    name=tool.name,
                    description=tool.description or "",
                    input_schema=dict(input_schema) if isinstance(input_schema, dict) else {},
                )
            )
        return specs

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> MCPToolCallResult:
        if self._session is None:
            raise MCPClientError("MCP client session is not connected.")
        try:
            result = await self._session.call_tool(tool_name, arguments or {})
        except Exception as exc:
            return MCPToolCallResult(
                tool_name=tool_name,
                is_error=True,
                content={"error": "MCP tool call timed out or failed."},
            )
        return _parse_mcp_call_result(tool_name, result)
