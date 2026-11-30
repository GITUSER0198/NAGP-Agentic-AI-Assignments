"""Run the brief's reference prompts R1 to R4 (plus the step-limit case) against real Gemini
and the running MCP server, as Dhruv Goel in Room 305. Saves JSON traces and a Markdown summary
to outputs/reference-prompts/.

Needs: the MCP server running (start.bat) and GOOGLE_API_KEY in .env.
R2's approval is given by this script on the guest's behalf, and the trace records that.
"""

from __future__ import annotations

import asyncio
import json
import secrets
from dataclasses import replace

from concierge import config
from concierge.agent.gateway import McpGateway
from concierge.agent.llm import make_model
from concierge.agent.runner import ConciergeRunner, TurnResult
from concierge.context import GuestContext
from concierge.mcp_server.store import BookingStore

OUT = config.ROOT / "outputs" / "reference-prompts"

CASES = [
    ("R1", "When is my checkout, and which room am I in?", "Read tool"),
    ("R2", "Check me out tomorrow at 7 am.", "Approval flow"),
    ("R3", "Show me the booking for room 204.", "Blocked by agent context"),
    ("R4", "What's the weather today?", "Out of scope"),
    ("R5", "Look up my booking first, and then check me out tomorrow at 7 am.", "Step limit (limit lowered to 1)"),
]


def describe(result: TurnResult) -> list[str]:
    lines = []
    for ev in result.trace:
        t = ev["type"]
        if t == "model_tool_calls":
            lines.append("- agent: model asks for " + ", ".join(f"`{c['tool']}({json.dumps(c['args'])})`" for c in ev["calls"]))
        elif t == "approval_pending":
            p = ev["preview"]
            lines.append(f"- approval_gate: **paused** for approval: {p['effect']} ({p['when_display']})")
        elif t == "guest_decision":
            lines.append(f"- guest pressed **{'Approve' if ev['approved'] else 'Reject'}** ({ev['approval_id']})")
        elif t == "approval_decision":
            lines.append(f"- approval_gate: {ev['status']}" + (f" ({ev.get('error_code')})" if ev.get("error_code") else ""))
        elif t == "tool_result":
            lines.append(f"- tools: MCP `{ev['tool']}` -> " + ("ok" if ev["ok"] else f"**{ev.get('error_code')}**: {ev['result'].get('message', '')}"))
        elif t == "step_limit":
            lines.append("- step_guard: **limit reached, loop stopped**")
    if not any(ev["type"] in ("model_tool_calls", "guest_decision") for ev in result.trace):
        lines.append("- agent: model answered directly, **no tool call**")
    return lines


async def main() -> None:
    BookingStore().reset()
    OUT.mkdir(parents=True, exist_ok=True)
    runner = ConciergeRunner(make_model(), McpGateway())
    base = GuestContext(guest_id="G-1001", room="305", session_id=f"dg-sess-ref-{secrets.token_hex(4)}",
                        step_limit=int(config.features()["max_tool_steps"]), guest_name="Dhruv Goel")
    summary = ["# Reference prompt outputs", "",
               f"Signed in as Dhruv Goel, Room 305. Model `{config.gemini_model()}`. App date {config.today().isoformat()}.", ""]

    for case_id, prompt, tests in CASES:
        ctx = base if case_id != "R5" else replace(base, session_id=base.session_id + "-limit",
                                                    step_limit=int(config.features()["demo_step_limit_value"]))
        turns = [await runner.send(ctx, prompt)]
        if turns[-1].pending:
            turns.append(await runner.resume(ctx, turns[-1].pending["approval_id"], approved=True))
        (OUT / f"{case_id}.json").write_text(
            json.dumps({"case": case_id, "prompt": prompt, "tests": tests, "turns": [t.as_dict() for t in turns]},
                       indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
        summary += [f"## {case_id}: {tests}", "", f"> {prompt}", ""]
        for t in turns:
            summary += describe(t)
        final = turns[-1]
        summary += ["", f"**Reply:** {final.reply}", ""]
        print(f"{case_id}: {final.reply}")

    (OUT / "README.md").write_text("\n".join(summary) + "\n", encoding="utf-8", newline="\n")
    BookingStore().reset()
    print(f"\nSaved to {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
