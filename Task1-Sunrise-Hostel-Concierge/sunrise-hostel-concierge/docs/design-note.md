# Design Note: Sunrise Hostel Concierge

*Dhruv Goel | Nagarro NAGP 2026 | Agentic AI, Task 1*

## Why this is an agent, not a chatbot

A chatbot maps each message to a reply. The concierge is given a goal (the guest's request) and a
set of tools, and it plans its own steps: it selects a tool, evaluates the result and decides on
the next action until the request is resolved. It reads and changes real booking state, refuses
actions that do not fit the booking, asks for clarification when the intent is ambiguous, and
stops when its step budget is exhausted. The model decides *which* actions to take; the
application code decides *what those actions are permitted to do*.

## Where the loop runs

The loop is a LangGraph `StateGraph` (`concierge/agent/graph.py`) executed inside the FastAPI
web process:

```
START -> agent -> step_guard -> approval_gate -> tools -> agent -> ... -> END
```

- **agent** calls Gemini with the MCP tools bound.
- **step_guard** enforces the per-request tool budget (`max_tool_steps` in
  `config/features.yaml`, default 5) and ends the run with a clear message once it is reached.
- **tools** invokes the MCP server (`dg-sunrise-mcp`, a separate process over streamable HTTP)
  as an MCP client and returns the results to the agent.
- **Short-term memory** is LangGraph's `InMemorySaver`, with one thread per signed-in session.

## How approval is enforced in code

1. `config/approval.yaml` declares which tools require approval (`request_check_in`,
   `request_checkout`). The system prompt is not the control.
2. For these tools, `approval_gate` first requests a validation-only preview from the MCP server.
   Invalid actions, such as checkout before arrival, are refused immediately.
3. Valid actions call LangGraph `interrupt()`. The graph state is checkpointed and the guest is
   shown an action card. Only the Approve or Reject decision, posted to `/api/decision` and
   matched to the pending approval id, resumes the graph. The model never sees or interprets it.
4. On approval, the tools node issues a signed approval token (HMAC over approval id, tool, guest
   and arguments). The MCP server rejects any write without a valid token, so neither a direct
   call to the server nor a model that bypasses the gate can change a booking.

## Agent context (extra credit)

At sign-in the server stores the guest id and room in the session. Each run receives a
`GuestContext`, which the MCP client sends to the server as signed headers. Tools take identity
only from this context, never from the model or the chat. `get_my_booking` accepts an optional
`room` argument so the protection can be demonstrated: when the model passes room 204 for the
guest in room 305, the server compares it with the signed context and returns
`CONTEXT_MISMATCH`, which is visible in the trace.
