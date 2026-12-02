# Sunrise Hostel Concierge

A single AI agent that helps a signed-in guest of **Sunrise Hostel** (fictional, all data is
mock) look up their booking and request check-in or checkout.

- a **tool-calling loop** built as a LangGraph `StateGraph`, with a hard **step limit**
- tools served by a separate **MCP server** (`dg-sunrise-mcp`, streamable HTTP)
- **human approval enforced in code** (LangGraph `interrupt()` plus a signed approval token the
  MCP server checks), driven by a config file
- **agent context**: guest id and room come from the app session as a signed context object,
  never from the model or the chat
- **short-term memory** per session

Built by Dhruv Goel for the Nagarro NAGP 2026 Agentic AI assignment (Task 1).

## Deliverables

| Deliverable | Where |
|---|---|
| Working code and README | This folder, starting with this README |
| Mock data file | `data/bookings.json` (5 guests, including one checked out and one not yet arrived) |
| Output for the reference prompts | Traces in `outputs/reference-prompts/` (R1 to R4, plus the step limit as R5) and screenshots in `outputs/screenshots/` |
| Short design note | `docs/design-note.md` |
| Demo video | `SunriseHostelConcierge-demo-DhruvGoel.mp4`, submitted with the zip upload (too large for GitHub) |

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

| Requirement | Where |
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

Python 3.12+, LangGraph, LangChain Google GenAI (Gemini 3.5 Flash-Lite), the official MCP Python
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

### Guest and staff views

The guest view follows your display theme. Use the sun or moon button to save a light or dark
preference in this browser. Booking lookups show dates, balance and the upcoming checklist below
the reply. Check-in and checkout requests show an approval card before any booking change.

Open `/advanced` directly and turn on *Advanced mode on this browser*. After signing in,
use *Advanced* in the guest header to see the request trace, change the demo step limit or
reset the demo bookings. The switch only changes what this browser displays. The settings and
reset endpoints remain available regardless of the switch. Requests are also saved as JSON
under `data/traces/` (newest 200 kept).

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

**Reset.** *Advanced > Reset demo data* in the app, or `python scripts/reset_data.py`, deletes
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
