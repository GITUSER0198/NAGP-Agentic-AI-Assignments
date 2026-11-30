"""The guest context object and how it travels from the app to the MCP server.

The web app knows who is signed in. It puts guest_id and room into a GuestContext,
signs it with a secret shared only with the MCP server, and sends it as HTTP headers
on every MCP call. The model never sees or supplies these values, and nothing the guest
types can change them.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import asdict, dataclass

from concierge import config

CONTEXT_HEADER = "x-dg-guest-context"
SIGNATURE_HEADER = "x-dg-guest-signature"
APPROVAL_ID_HEADER = "x-dg-approval-id"
APPROVAL_TOKEN_HEADER = "x-dg-approval-token"
PREVIEW_HEADER = "x-dg-preview"

MAX_CONTEXT_AGE_SECONDS = 300


@dataclass(frozen=True)
class GuestContext:
    """Who is signed in. Built by the app from the server-side session only."""

    guest_id: str
    room: str
    session_id: str
    step_limit: int
    guest_name: str = ""


class ContextError(Exception):
    """The guest context header is missing, tampered with or expired."""


def _sign(payload: bytes) -> str:
    return hmac.new(config.signing_secret(), payload, hashlib.sha256).hexdigest()


def context_headers(ctx: GuestContext) -> dict[str, str]:
    body = {"guest_id": ctx.guest_id, "room": ctx.room, "session_id": ctx.session_id, "iat": int(time.time())}
    payload = base64.urlsafe_b64encode(json.dumps(body, sort_keys=True).encode("utf-8"))
    return {CONTEXT_HEADER: payload.decode("ascii"), SIGNATURE_HEADER: _sign(payload)}


def verify_context(headers: dict[str, str]) -> dict[str, str]:
    """Return {guest_id, room, session_id} if the headers carry a valid, fresh signature."""
    payload = headers.get(CONTEXT_HEADER)
    signature = headers.get(SIGNATURE_HEADER)
    if not payload or not signature:
        raise ContextError("Missing guest context. The request did not come from a signed-in session.")
    if not hmac.compare_digest(_sign(payload.encode("ascii")), signature):
        raise ContextError("Guest context signature is not valid.")
    body = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
    if abs(time.time() - int(body.get("iat", 0))) > MAX_CONTEXT_AGE_SECONDS:
        raise ContextError("Guest context has expired.")
    return {"guest_id": body["guest_id"], "room": body["room"], "session_id": body["session_id"]}


def canonical_args(args: dict) -> str:
    return json.dumps(args or {}, sort_keys=True, separators=(",", ":"))


def approval_token(approval_id: str, tool: str, guest_id: str, args: dict) -> str:
    """Token the agent sends only after the guest clicked Approve for this exact call."""
    message = f"{approval_id}|{tool}|{guest_id}|{canonical_args(args)}".encode("utf-8")
    return _sign(message)


def verify_approval(headers: dict[str, str], tool: str, guest_id: str, args: dict) -> bool:
    approval_id = headers.get(APPROVAL_ID_HEADER, "")
    token = headers.get(APPROVAL_TOKEN_HEADER, "")
    if not approval_id or not token:
        return False
    return hmac.compare_digest(approval_token(approval_id, tool, guest_id, args), token)


def as_dict(ctx: GuestContext) -> dict:
    return asdict(ctx)
