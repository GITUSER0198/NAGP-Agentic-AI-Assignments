"""The agent loop, as a LangGraph StateGraph.

    START -> agent --(tool calls)--> step_guard --> approval_gate --> tools --> agent ...
    agent --(final answer)--> END
    step_guard --(limit reached)--> END

* agent          asks Gemini what to do next, with the MCP tools bound.
* step_guard     stops the loop once this message has used its tool-step budget.
* approval_gate  for tools listed in config/approval.yaml: validates the action with the MCP
                 server (preview, nothing written), then pauses the graph with interrupt()
                 until the guest presses Approve or Reject. The model never sees the click.
* tools          calls the MCP server. Approved actions carry a signed approval token, so the
                 server itself refuses any write that did not pass the gate.

Identity (guest id, room) is in the run context (GuestContext), not in the messages, and is
attached to MCP calls as signed headers by the gateway.
"""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt

from concierge import config
from concierge.agent.gateway import ToolGateway, to_model_tools
from concierge.context import GuestContext
from concierge.timefmt import fmt_date, fmt_time


def _merge(old: dict | None, new: dict | None) -> dict:
    if new is None:
        return old or {}
    if new.get("__reset__"):
        return {k: v for k, v in new.items() if k != "__reset__"}
    return {**(old or {}), **new}


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    tool_steps: int
    decisions: Annotated[dict[str, Any], _merge]
    stopped: bool


def approval_id_for(session_id: str, tool_call_id: str) -> str:
    digest = hashlib.sha256(f"{session_id}|{tool_call_id}".encode("utf-8")).hexdigest()[:12]
    return f"dg-apr-{digest}"


def action_args(call: dict[str, Any]) -> dict[str, Any]:
    """Approval tools always carry exactly {"when": ...} so the approval token is stable."""
    return {"when": str((call.get("args") or {}).get("when") or "now")}


def _last_ai(state: AgentState) -> AIMessage | None:
    for message in reversed(state["messages"]):
        if isinstance(message, AIMessage):
            return message
    return None


def _system_prompt(ctx: GuestContext) -> str:
    now = config.now()
    return config.strings()["system_prompt"].format(
        hostel_name="Sunrise Hostel",
        first_name=(ctx.guest_name or "the guest").split()[0],
        today=fmt_date(now.date()),
        now=fmt_time(now.time()),
    )


def build_graph(model: BaseChatModel, gateway: ToolGateway, checkpointer=None):
    bound: dict[str, Any] = {}

    async def _model():
        if "model" not in bound:
            tools = await gateway.list_tools()
            bound["model"] = model.bind_tools(to_model_tools(tools))
        return bound["model"]

    async def agent(state: AgentState, runtime: Runtime[GuestContext]):
        llm = await _model()
        reply = await llm.ainvoke([SystemMessage(_system_prompt(runtime.context)), *state["messages"]])
        return {"messages": [reply]}

    def after_agent(state: AgentState) -> str:
        last = _last_ai(state)
        return "step_guard" if last is not None and last.tool_calls else END

    def step_guard(state: AgentState, runtime: Runtime[GuestContext]):
        calls = _last_ai(state).tool_calls
        limit = runtime.context.step_limit
        if state.get("tool_steps", 0) + len(calls) <= limit:
            return Command(goto="approval_gate")
        skipped = [
            ToolMessage(
                content=json.dumps({"ok": False, "error_code": "STEP_LIMIT", "message": "Not run: step limit reached."}),
                tool_call_id=c["id"],
                name=c["name"],
            )
            for c in calls
        ]
        stop = AIMessage(content=config.strings()["step_limit_message"].format(limit=limit).strip())
        return Command(goto=END, update={"messages": [*skipped, stop], "stopped": True})

    async def approval_gate(state: AgentState, runtime: Runtime[GuestContext]):
        ctx = runtime.context
        decisions: dict[str, Any] = {}
        for call in _last_ai(state).tool_calls:
            if call["name"] not in config.approval_required_tools():
                continue
            args = action_args(call)
            try:
                preview = await gateway.call(call["name"], args, ctx, preview=True)
            except Exception:
                preview = {"ok": False, "error_code": "SERVICE_ERROR", "message": config.strings()["errors"]["mcp_unavailable"]}
            if not preview.get("ok"):
                decisions[call["id"]] = {"status": "invalid", "result": preview}
                continue
            approval_id = approval_id_for(ctx.session_id, call["id"])
            answer = interrupt({"approval_id": approval_id, "tool": call["name"], "args": args, "preview": preview})
            approved = isinstance(answer, dict) and answer.get("approval_id") == approval_id and answer.get("approved") is True
            decisions[call["id"]] = {"status": "approved" if approved else "rejected", "approval_id": approval_id}
        return {"decisions": decisions}

    async def tools(state: AgentState, runtime: Runtime[GuestContext]):
        ctx = runtime.context
        decisions = state.get("decisions") or {}
        results: list[ToolMessage] = []
        calls = _last_ai(state).tool_calls
        for call in calls:
            needs_approval = call["name"] in config.approval_required_tools()
            decision = decisions.get(call["id"], {})
            try:
                if needs_approval and decision.get("status") == "invalid":
                    result = decision["result"]
                elif needs_approval and decision.get("status") != "approved":
                    result = {"ok": False, "error_code": "REJECTED", "message": config.strings()["rejected_tool_result"]}
                elif needs_approval:
                    result = await gateway.call(call["name"], action_args(call), ctx, approval_id=decision["approval_id"])
                else:
                    result = await gateway.call(call["name"], call.get("args") or {}, ctx)
            except Exception:
                result = {"ok": False, "error_code": "SERVICE_ERROR", "message": config.strings()["errors"]["mcp_unavailable"]}
            results.append(ToolMessage(content=json.dumps(result, ensure_ascii=False), tool_call_id=call["id"], name=call["name"]))
        return {"messages": results, "tool_steps": state.get("tool_steps", 0) + len(calls)}

    builder = StateGraph(AgentState, context_schema=GuestContext)
    builder.add_node("agent", agent)
    builder.add_node("step_guard", step_guard, destinations=("approval_gate", END))
    builder.add_node("approval_gate", approval_gate)
    builder.add_node("tools", tools)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", after_agent, ["step_guard", END])
    builder.add_edge("approval_gate", "tools")
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)


def new_turn_input(message) -> dict[str, Any]:
    """Input for one guest message: the message plus a fresh step budget."""
    return {"messages": [message], "tool_steps": 0, "decisions": {"__reset__": True}, "stopped": False}
