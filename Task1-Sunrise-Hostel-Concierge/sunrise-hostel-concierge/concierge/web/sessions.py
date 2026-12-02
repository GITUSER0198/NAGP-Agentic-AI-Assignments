"""Server-side sessions for the mock sign-in.

The browser only holds an opaque random cookie. Guest id and room live here, on the server,
and are turned into a GuestContext for each agent run.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass, field

from concierge import config
from concierge.context import GuestContext

COOKIE = "dg_session"


@dataclass
class Session:
    session_id: str
    guest_id: str
    room: str
    guest_name: str
    demo_step_limit: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def context(self) -> GuestContext:
        feats = config.features()
        limit = int(feats["demo_step_limit_value"]) if self.demo_step_limit else int(feats["max_tool_steps"])
        return GuestContext(
            guest_id=self.guest_id,
            room=self.room,
            session_id=self.session_id,
            step_limit=limit,
            guest_name=self.guest_name,
        )


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create(self, guest: dict) -> Session:
        sid = f"dg-sess-{secrets.token_urlsafe(18)}"
        session = Session(session_id=sid, guest_id=guest["guest_id"], room=guest["room"], guest_name=guest["name"])
        self._sessions[sid] = session
        return session

    def get(self, sid: str | None) -> Session | None:
        return self._sessions.get(sid or "")

    def drop(self, sid: str | None) -> None:
        self._sessions.pop(sid or "", None)
