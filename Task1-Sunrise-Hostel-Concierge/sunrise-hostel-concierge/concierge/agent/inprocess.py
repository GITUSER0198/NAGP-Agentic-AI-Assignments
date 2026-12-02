"""A gateway that runs the MCP server's dispatch in-process, for tests and offline runs.

It builds exactly the same signed headers as the HTTP gateway, so the identity and approval
checks under test are the real ones.
"""

from __future__ import annotations

import json
from typing import Any

from concierge.context import (
    APPROVAL_ID_HEADER,
    APPROVAL_TOKEN_HEADER,
    PREVIEW_HEADER,
    GuestContext,
    approval_token,
    context_headers,
)
from concierge.mcp_server.server import dispatch, mcp
from concierge.mcp_server.store import BookingStore


class InProcessGateway:
    def __init__(self, store: BookingStore):
        self.store = store
        self.calls: list[dict[str, Any]] = []

    async def list_tools(self) -> list[dict[str, Any]]:
        tools = await mcp.list_tools()
        return [{"name": t.name, "description": t.description or "", "input_schema": t.inputSchema} for t in tools]

    async def call(self, name, args, ctx: GuestContext, *, preview=False, approval_id=None):
        headers = context_headers(ctx)
        if preview:
            headers[PREVIEW_HEADER] = "1"
        if approval_id:
            headers[APPROVAL_ID_HEADER] = approval_id
            headers[APPROVAL_TOKEN_HEADER] = approval_token(approval_id, name, ctx.guest_id, args)
        self.calls.append({"tool": name, "args": args, "preview": preview, "approval_id": approval_id})
        return json.loads(json.dumps(dispatch(self.store, name, args, headers)))
