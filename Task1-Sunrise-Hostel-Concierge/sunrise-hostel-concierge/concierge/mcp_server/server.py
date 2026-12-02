"""dg-sunrise-mcp: the MCP server that serves the concierge's tools over streamable HTTP.

Two types of tools:
  * read-only:          get_my_booking
  * approval required:  request_check_in, request_checkout  (listed in config/approval.yaml)

Identity comes only from the signed guest-context headers, never from tool arguments.
Approval-required tools refuse to change anything without a valid approval token.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from concierge import config
from concierge.context import PREVIEW_HEADER, ContextError, verify_approval, verify_context
from concierge.mcp_server import service
from concierge.mcp_server.store import BookingStore

log = logging.getLogger("dg-sunrise-mcp")
store = BookingStore()

_s = config.settings()
mcp = FastMCP(
    name="dg-sunrise-mcp",
    instructions="Sunrise Hostel booking tools for the signed-in guest.",
    host=_s["host"],
    port=int(_s["mcp_port"]),
    streamable_http_path=_s["mcp_path"],
    stateless_http=True,
    json_response=True,
)

ACTIONS = {"request_check_in": "check_in", "request_checkout": "checkout"}


def dispatch(booking_store: BookingStore, tool: str, args: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    """Everything a tool call does after transport: verify identity, check approval, run the rule."""
    headers = {k.lower(): v for k, v in headers.items()}
    try:
        guest = verify_context(headers)
    except ContextError as exc:
        log.warning("CONTEXT_REJECTED tool=%s %s", tool, exc)
        return {"ok": False, "error_code": "UNAUTHENTICATED", "message": str(exc)}

    if tool == "get_my_booking":
        return service.get_my_booking(booking_store, guest, str(args.get("room") or ""))

    if tool in ACTIONS:
        when = str(args.get("when") or "now")
        preview = headers.get(PREVIEW_HEADER) == "1"
        approved = False
        if not preview:
            approved = tool not in config.approval_required_tools() or verify_approval(
                headers, tool, guest["guest_id"], {"when": when}
            )
        return service.request_change(booking_store, guest, ACTIONS[tool], when, preview=preview, approved=approved)

    return {"ok": False, "error_code": "UNKNOWN_TOOL", "message": f"Unknown tool {tool}."}


def _headers(ctx: Context) -> dict[str, str]:
    request = getattr(ctx.request_context, "request", None)
    return dict(request.headers.items()) if request is not None else {}


def _respond(result: dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
def get_my_booking(ctx: Context, room: str = "") -> str:
    """Read-only. Look up the signed-in guest's own booking: room, check-in and checkout dates,
    status, any scheduled check-in or checkout, balance due and the guest checklist for the next step.

    The guest's identity comes from the app session, so no arguments are needed. Pass `room` only
    if the guest explicitly names a room number; the server checks it against the session.
    """
    return _respond(dispatch(store, "get_my_booking", {"room": room}, _headers(ctx)))


@mcp.tool()
def request_check_in(ctx: Context, when: str = "now") -> str:
    """Requires guest approval. Check the signed-in guest in, or record their arrival time.

    `when` is the guest's own words for the time, for example "now", "today 4 pm" or
    "tomorrow 10 am". Leave it as "now" if they want to check in right away.
    """
    return _respond(dispatch(store, "request_check_in", {"when": when}, _headers(ctx)))


@mcp.tool()
def request_checkout(ctx: Context, when: str = "now") -> str:
    """Requires guest approval. Check the signed-in guest out now, or schedule their checkout.

    `when` is the guest's own words for the time, for example "now", "tomorrow at 7 am" or
    "Tuesday 10:30 AM". Pass their words as they said them; the server works out the date.
    """
    return _respond(dispatch(store, "request_checkout", {"when": when}, _headers(ctx)))
