"""Runs one guest turn through the graph and records a readable trace of every step."""

from __future__ import annotations

import json
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from concierge import config
from concierge.agent.gateway import ToolGateway
from concierge.agent.graph import build_graph, new_turn_input
from concierge.agent.llm import message_text
from concierge.context import GuestContext


@dataclass
class TurnResult:
    request_id: str
    reply: str = ""
    pending: dict[str, Any] | None = None
    stopped: bool = False
    trace: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "reply": self.reply,
            "pending": self.pending,
            "stopped": self.stopped,
            "trace": self.trace,
        }


def _summarise_tool(message: ToolMessage) -> dict[str, Any]:
    try:
        payload = json.loads(message.content)
    except (TypeError, json.JSONDecodeError):
        payload = {"message": str(message.content)}
    event = {"type": "tool_result", "tool": message.name, "ok": bool(payload.get("ok")), "result": payload}
    if payload.get("error_code"):
        event["error_code"] = payload["error_code"]
    return event


class ConciergeRunner:
    def __init__(self, model, gateway: ToolGateway, checkpointer=None):
        self.checkpointer = checkpointer or InMemorySaver()
        self.graph = build_graph(model, gateway, self.checkpointer)

    async def _drive(self, graph_input, ctx: GuestContext, result: TurnResult) -> TurnResult:
        cfg = {"configurable": {"thread_id": ctx.session_id}, "recursion_limit": 50}
        started = time.perf_counter()
        async for update in self.graph.astream(graph_input, cfg, context=ctx, stream_mode="updates"):
            for node, value in update.items():
                at = round((time.perf_counter() - started) * 1000)
                if node == "__interrupt__":
                    pending = value[0].value
                    result.pending = pending
                    result.trace.append({"type": "approval_pending", "node": "approval_gate", "ms": at, **pending})
                    continue
                self._trace_node(node, value or {}, at, result)
        if result.pending is None:
            state = await self.graph.aget_state(cfg)
            messages = state.values.get("messages", [])
            last = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
            result.reply = message_text(last) if last else ""
            result.stopped = bool(state.values.get("stopped"))
        return result

    def _trace_node(self, node: str, value: dict[str, Any], at: int, result: TurnResult) -> None:
        messages = value.get("messages", [])
        if node == "agent":
            for m in messages:
                if isinstance(m, AIMessage) and m.tool_calls:
                    result.trace.append(
                        {"type": "model_tool_calls", "node": node, "ms": at,
                         "calls": [{"tool": c["name"], "args": c.get("args") or {}} for c in m.tool_calls]}
                    )
                elif isinstance(m, AIMessage):
                    result.trace.append({"type": "model_reply", "node": node, "ms": at, "text": message_text(m)})
        elif node == "step_guard":
            if value.get("stopped"):
                result.trace.append({"type": "step_limit", "node": node, "ms": at, "message": message_text(messages[-1])})
            else:
                result.trace.append({"type": "step_guard_ok", "node": node, "ms": at})
        elif node == "approval_gate":
            for call_id, decision in (value.get("decisions") or {}).items():
                event = {"type": "approval_decision", "node": node, "ms": at, "status": decision.get("status")}
                if decision.get("status") == "invalid":
                    event["error_code"] = decision["result"].get("error_code")
                    event["message"] = decision["result"].get("message")
                result.trace.append(event)
        elif node == "tools":
            for m in messages:
                if isinstance(m, ToolMessage):
                    result.trace.append({**_summarise_tool(m), "node": node, "ms": at})
            result.trace.append({"type": "steps_used", "node": node, "ms": at, "tool_steps": value.get("tool_steps")})

    async def send(self, ctx: GuestContext, text: str) -> TurnResult:
        result = TurnResult(request_id=f"dg-req-{secrets.token_hex(4)}")
        result.trace.append({"type": "guest_message", "ms": 0, "text": text, "step_limit": ctx.step_limit,
                             "at": datetime.now().isoformat(timespec="seconds")})
        return await self._drive(new_turn_input(HumanMessage(text)), ctx, result)

    async def resume(self, ctx: GuestContext, approval_id: str, approved: bool) -> TurnResult:
        result = TurnResult(request_id=f"dg-req-{secrets.token_hex(4)}")
        result.trace.append({"type": "guest_decision", "ms": 0, "approval_id": approval_id,
                             "approved": approved, "at": datetime.now().isoformat(timespec="seconds")})
        return await self._drive(Command(resume={"approval_id": approval_id, "approved": approved}), ctx, result)

    async def pending_approval(self, ctx: GuestContext) -> dict[str, Any] | None:
        state = await self.graph.aget_state({"configurable": {"thread_id": ctx.session_id}})
        for task in state.tasks or ():
            for item in task.interrupts or ():
                return item.value
        return None


def write_trace(result: TurnResult, ctx: GuestContext, kind: str = "turn") -> None:
    """Save one JSON trace per request under data/traces, keeping only the newest N."""
    if not config.features().get("runtime_traces", True):
        return
    folder = config.path_setting("runtime_trace_dir")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    body = {"request_id": result.request_id, "kind": kind, "guest_id": ctx.guest_id, "room": ctx.room, **result.as_dict()}
    (folder / f"{stamp}-{result.request_id}.json").write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    keep = int(config.settings().get("runtime_trace_keep", 200))
    files = sorted(folder.glob("*.json"))
    for old in files[:-keep] if len(files) > keep else []:
        old.unlink(missing_ok=True)
