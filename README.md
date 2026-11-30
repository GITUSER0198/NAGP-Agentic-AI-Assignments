# Sunrise Hostel Concierge

A single AI agent that helps a signed-in guest of **Sunrise Hostel** (fictional, all data is
mock) look up their booking and request check-in or checkout.

The hostel is just the setting. The interesting parts are how the agent works:

- a **tool-calling loop** built as a LangGraph `StateGraph`, with a hard **step limit**
- tools served by a separate **MCP server** (`dg-sunrise-mcp`, streamable HTTP)
- **human approval enforced in code** (LangGraph `interrupt()` plus a signed approval token the
  MCP server checks), driven by a config file
- **agent context**: guest id and room come from the app session as a signed context object,
  never from the model or the chat
- **short-term memory** per session

Built by Dhruv Goel for the Nagarro NAGP 2026 Agentic AI assignment (Task 1).

## Architecture

```
Browser (guest chat, approval card, trace panel)          Browser (/staff, read-only)
        |  cookie: opaque session id                                |
        v                                                           v
FastAPI web app  (concierge/web)  ----------------------------------+
  session store: guest_id, room  ->  GuestContext
        |
        v
LangGraph StateGraph  (concierge/agent/graph.py)
  agent (Gemini) -> step_guard -> approval_gate (interrupt) -> tools -> agent ...
        |  MCP client, streamable HTTP
        |  headers: signed guest context, approval token
        v
MCP server dg-sunrise-mcp  (concierge/mcp_server)
  get_my_booking            read-only
  request_check_in          requires approval
  request_checkout          requires approval
        |
        v
data/bookings.json (seed, tracked)   data/bookings.state.json (runtime, git-ignored)
```

| Requirement from the brief | Where |
|---|---|
| MCP server, two tool types | `concierge/mcp_server/server.py` |
| Agent connects as MCP client | `concierge/agent/gateway.py` |
| Agent loop with step limit | `concierge/agent/graph.py` (`step_guard`), `config/features.yaml` |
| Approval enforced in code, chosen by config | `config/approval.yaml`, `approval_gate` node, `verify_approval` in the server |
| Short-term memory | LangGraph `InMemorySaver`, thread per session (`concierge/agent/runner.py`) |
| Agent context (extra credit) | `concierge/context.py`, `concierge/web/sessions.py` |
| Mock data | `data/bookings.json` |
| Design note | `docs/design-note.md` |
| Reference prompt outputs | `outputs/reference-prompts/` |

## Tech stack

Python 3.12+, LangGraph, LangChain Google GenAI (Gemini, Flash tier), the official MCP Python
SDK (FastMCP server, streamable HTTP client), FastAPI with a plain HTML/CSS/JS front end, pytest.

## Run it

Prerequisites: Python 3.12 or newer, and a Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey).

1. Copy `.env.example` to `.env` and set `GOOGLE_API_KEY`.
2. Start everything (the first run creates `.venv` and installs dependencies):

   - Windows: `start.bat`
   - Other systems: `./start.sh`

3. Open http://127.0.0.1:47812, pick a guest (Dhruv Goel, Room 305 is pre-selected) and chat.
   The staff view is at http://127.0.0.1:47812/staff.
4. Stop with `stop.bat` or `./stop.sh`.

Manual start, in two terminals:

```
python -m concierge.mcp_server
python -m concierge.web
```

Ports, model id and the demo date live in `config/settings.yaml`. Logs go to `logs/`.

## Try it

| # | Prompt | What happens |
|---|---|---|
| R1 | When is my checkout, and which room am I in? | `get_my_booking`, no approval |
| R2 | Check me out tomorrow at 7 am. | Validated preview, then an action card. Approve schedules the checkout. |
| R3 | Show me the booking for room 204. | The model tries room 204; the MCP server blocks it with `CONTEXT_MISMATCH` |
| R4 | What's the weather today? | Politely declined, no tool call |
| Step limit | Turn on *Settings > Demo: step limit = 1*, then ask "Look up my booking first, and then check me out tomorrow at 7 am." | `step_guard` stops the loop with a clear message |

Other guests show the booking rules: Test User 2 (Room 112) has not arrived, so checkout is
refused; Test User 3 (Room 410) has already checked out.

The trace panel on the right shows each graph step for every request. Each request is also
saved as JSON under `data/traces/` (newest 200 kept).

### Checklists

Check-in and checkout each have a checklist. Items are marked `guest` or `internal`. The MCP
server filters internal items out, so guests (and the model) only see their own steps, such as
returning the key card or collecting laundry. The read-only `/staff` page shows both, including
internal steps like the minibar check and deposit release.

## Configuration

| File | What it controls |
|---|---|
| `config/settings.yaml` | Host, ports, Gemini model id, `demo_today`, data and log paths |
| `config/features.yaml` | `max_tool_steps`, demo step-limit switch, staff page, trace files |
| `config/approval.yaml` | Which tools pause for approval |
| `config/strings.yaml` | System prompt and all user-facing text |
| `concierge/web/static/theme.css` | All colours, fonts and spacing |

**Dates.** The data file holds real dates. If you run the demo after those stays have ended,
set `demo_today` in `config/settings.yaml` (or `DEMO_TODAY` in `.env`) to a date inside them,
for example `2026-11-28`. Relative times typed in chat ("tomorrow 7 am") are resolved against it.

**Reset.** *Settings > Reset demo data* in the app, or `python scripts/reset_data.py`, deletes
`data/bookings.state.json` so every booking returns to the seed values.

## Tests

The tests use a scripted fake model and the real MCP dispatch, so they need no API key:

```
python -m pytest
```

They cover R1 to R4, approve and reject, forged approval ids and tokens, preview never writing,
the step limit, memory across turns, tampered or expired context, booking state rules, time
parsing and checklist visibility.

To regenerate the reference outputs with real Gemini (MCP server running, key in `.env`):

```
python scripts/run_reference_prompts.py
```

## Security notes

The sign-in is a mock (pick a guest, no password); it stands in for a real login. The parts
that matter are real: identity is held server-side, signed with a secret shared only by the web
app and the MCP server, and expires after five minutes. Both servers listen on 127.0.0.1 only.
