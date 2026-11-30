"""MCP client side: how the agent lists and calls the hostel tools.

Each call opens a short streamable-HTTP session to dg-sunrise-mcp and attaches the signed
guest context (and, for approved actions, the approval token) as HTTP headers. The model
only ever supplies the tool's own arguments.
"""

from __future__ import annotations

import json
from typing import Any, Protocol

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from concierge import config
from concierge.context import (
    APPROVAL_ID_HEADER,
    APPROVAL_TOKEN_HEADER,
    PREVIEW_HEADER,
    GuestContext,
    approval_token,
    context_headers,
)


class ToolGateway(Protocol):
    async def list_tools(self) -> list[dict[str, Any]]: ...

    async def call(
        self,
        name: str,
        args: dict[str, Any],
        ctx: GuestContext,
        *,
        preview: bool = False,
        approval_id: str | None = None,
    ) -> dict[str, Any]: ...


class McpGateway:
    """Talks to the real MCP server over streamable HTTP."""

    def __init__(self, url: str | None = None):
        self.url = url or config.mcp_url()
        self._tools: list[dict[str, Any]] | None = None

    async def _session_call(self, headers: dict[str, str], fn):
        async with httpx.AsyncClient(headers=headers, timeout=30) as http:
            async with streamable_http_client(self.url, http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    return await fn(session)

    async def list_tools(self) -> list[dict[str, Any]]:
        if self._tools is None:
            result = await self._session_call({}, lambda s: s.list_tools())
            self._tools = [
                {"name": t.name, "description": t.description or "", "input_schema": t.inputSchema}
                for t in result.tools
            ]
        return self._tools

    async def call(self, name, args, ctx, *, preview=False, approval_id=None):
        headers = context_headers(ctx)
        if preview:
            headers[PREVIEW_HEADER] = "1"
        if approval_id:
            headers[APPROVAL_ID_HEADER] = approval_id
            headers[APPROVAL_TOKEN_HEADER] = approval_token(approval_id, name, ctx.guest_id, args)
        result = await self._session_call(headers, lambda s: s.call_tool(name, args))
        text = "".join(getattr(c, "text", "") for c in result.content)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"ok": not result.isError, "message": text}


def to_model_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """MCP tool list -> function declarations the chat model can bind."""
    declared = []
    for t in tools:
        schema = dict(t["input_schema"] or {"type": "object", "properties": {}})
        schema.pop("title", None)
        props = {k: {kk: vv for kk, vv in v.items() if kk != "title"} for k, v in schema.get("properties", {}).items()}
        declared.append(
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": {"type": "object", "properties": props, "required": schema.get("required", [])},
                },
            }
        )
    return declared
