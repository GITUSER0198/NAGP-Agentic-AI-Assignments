# Design note: Sunrise Hostel Concierge

*Dhruv Goel, Nagarro NAGP 2026, Agentic AI Task 1*

**Why this is an agent and not a chatbot.** A chatbot maps a message to a reply. This concierge
is given a goal (the guest's request) and a set of tools, and it decides for itself, step by
step, which tool to call, reads the result, and decides again until it can answer. It acts on
real state (it schedules a checkout), it refuses actions that do not fit the booking, it asks
when the request is unclear, and it stops itself when it runs out of budget. The model chooses
the actions; the code decides what those actions are allowed to do.

**Where the loop runs.** In `concierge/agent/graph.py`, a LangGraph `StateGraph` running inside
the FastAPI process:

```
START -> agent -> step_guard -> approval_gate -> tools -> agent -> ... -> END
```

`agent` calls Gemini with the MCP tools bound. If Gemini answers with tool calls, `step_guard`
checks the per-message budget (`max_tool_steps` in `config/features.yaml`, default 5) and ends
the run with a clear message when it would be exceeded. `tools` calls the MCP server
(`dg-sunrise-mcp`, a separate process on streamable HTTP) as an MCP client, appends the results
and loops back to `agent`. Short-term memory is LangGraph's `InMemorySaver`, one thread per
signed-in session.

**How approval is enforced in code.** `config/approval.yaml` lists the tools that need approval
(`request_check_in`, `request_checkout`). For any such call, `approval_gate` first asks the MCP
server for a *preview* (validation only, nothing written), refuses invalid actions at once, and
otherwise calls LangGraph `interrupt()`. The graph is frozen in the checkpointer and the page
shows an action card. Only the Approve or Reject click, sent to `/api/decision` and matched to the
pending approval id, resumes the graph; Gemini never sees or interprets it. On approve, the
tools node signs an approval token (HMAC over approval id, tool, guest and arguments) and the MCP
server refuses any write without a valid token. So even a direct call to the MCP server, or a
model that skips the gate, cannot change a booking. The system prompt mentions approval only so
the model explains it well; it is not the safeguard.

**Agent context (extra credit).** On sign-in the server stores `guest_id` and `room` in the
session. Each run gets a `GuestContext` as LangGraph run context, and the MCP client sends it as
signed headers. Tools read identity only from those headers. `get_my_booking` accepts an
optional `room` on purpose: when Gemini passes "204" for Dhruv (Room 305), the server compares
it with the signed context and returns `CONTEXT_MISMATCH`, which the trace shows.
