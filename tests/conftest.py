import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

os.environ["DEMO_TODAY"] = "2026-11-28"
os.environ.setdefault("CONTEXT_SIGNING_SECRET", "test-secret-for-offline-tests-only-0123456789")

from concierge.agent.inprocess import InProcessGateway  # noqa: E402
from concierge.agent.runner import ConciergeRunner  # noqa: E402
from concierge.context import GuestContext  # noqa: E402
from concierge.mcp_server.store import BookingStore  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class ScriptedModel(BaseChatModel):
    """Fake chat model: returns the scripted replies in order and records what it was sent."""

    script: list[Any]
    seen: list[Any] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.seen.append({"tools": [t["function"]["name"] for t in tools]})
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        if not self.script:
            raise AssertionError("ScriptedModel ran out of replies")
        step = self.script.pop(0)
        message = step if isinstance(step, AIMessage) else AIMessage(content=step)
        return ChatResult(generations=[ChatGeneration(message=message)])


def call(tool: str, call_id: str, **args) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": tool, "args": args, "id": call_id, "type": "tool_call"}])


@pytest.fixture
def store(tmp_path) -> BookingStore:
    seed = tmp_path / "bookings.json"
    shutil.copy(ROOT / "data" / "bookings.json", seed)
    return BookingStore(seed_file=seed, state_file=tmp_path / "bookings.state.json")


@pytest.fixture
def dhruv() -> GuestContext:
    return GuestContext(guest_id="G-1001", room="305", session_id="sess-test-1", step_limit=5, guest_name="Dhruv Goel")


def make_runner(store, script):
    model = ScriptedModel(script=list(script), seen=[])
    gateway = InProcessGateway(store)
    return ConciergeRunner(model, gateway), model, gateway
