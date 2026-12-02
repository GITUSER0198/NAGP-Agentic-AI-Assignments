"""FastAPI app: serves the pages and the JSON API the pages call."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from concierge import config
from concierge.agent.gateway import McpGateway
from concierge.agent.llm import MissingApiKey, make_model
from concierge.agent.runner import ConciergeRunner, TurnResult, write_trace
from concierge.mcp_server.service import booking_view
from concierge.mcp_server.store import BookingStore
from concierge.web.sessions import COOKIE, Session, SessionStore

log = logging.getLogger("dg-sunrise-web")
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Sunrise Hostel Concierge", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def revalidate_pages(request: Request, call_next):
    """Make browsers check for a newer page, script or stylesheet on every load.

    The ETag still lets an unchanged file come back as a cheap 304, but an updated
    app.js or app.css is never mixed with a stale copy from the browser cache.
    """
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response

store = BookingStore()
sessions = SessionStore()
_runner: dict[str, ConciergeRunner] = {}


def get_runner() -> ConciergeRunner:
    if "r" not in _runner:
        _runner["r"] = ConciergeRunner(make_model(), McpGateway())
    return _runner["r"]


def _errors() -> dict[str, str]:
    return config.strings()["errors"]


def _session(request: Request) -> Session:
    session = sessions.get(request.cookies.get(COOKIE))
    if session is None:
        raise HTTPException(status_code=401, detail=_errors()["not_signed_in"])
    return session


class SignIn(BaseModel):
    guest_id: str


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class DecisionIn(BaseModel):
    approval_id: str
    approved: bool


class SettingsIn(BaseModel):
    demo_step_limit: bool


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/advanced")
def advanced_page() -> FileResponse:
    return FileResponse(STATIC / "advanced.html")


@app.get("/staff")
def staff_page() -> FileResponse:
    if not config.features().get("staff_page", True):
        raise HTTPException(status_code=404)
    return FileResponse(STATIC / "staff.html")


@app.get("/api/config")
def ui_config() -> dict:
    s, f = config.strings(), config.features()
    return {
        "title": s["app_title"],
        "tagline": s["app_tagline"],
        "footer": s["footer"],
        "max_tool_steps": f["max_tool_steps"],
        "demo_step_limit_switch": f["demo_step_limit_switch"],
        "demo_step_limit_value": f["demo_step_limit_value"],
        "show_timings": f.get("show_timings", False),
        "today": config.today().isoformat(),
    }


@app.get("/api/guests")
def guests() -> list[dict]:
    """The sign-in picker list (mock login: the hostel's own guest list)."""
    return [{"guest_id": g["guest_id"], "name": g["name"], "room": g["room"], "status": g["status"]} for g in store.guests()]


@app.post("/api/signin")
def signin(body: SignIn, request: Request, response: Response) -> dict:
    guest = store.find_guest(body.guest_id)
    if guest is None:
        raise HTTPException(status_code=404, detail="That guest was not found.")
    sessions.drop(request.cookies.get(COOKIE))
    session = sessions.create(guest)
    response.set_cookie(COOKIE, session.session_id, httponly=True, samesite="strict")
    return {"guest_name": session.guest_name, "room": session.room}


@app.post("/api/signout")
def signout(request: Request, response: Response) -> dict:
    sessions.drop(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/me")
async def me(request: Request) -> dict:
    session = _session(request)
    pending = None
    if "r" in _runner:
        pending = await _runner["r"].pending_approval(session.context())
    return {
        "guest_name": session.guest_name,
        "room": session.room,
        "demo_step_limit": session.demo_step_limit,
        "step_limit": session.context().step_limit,
        "pending": pending,
    }


@app.post("/api/settings")
def update_settings(body: SettingsIn, request: Request) -> dict:
    session = _session(request)
    if body.demo_step_limit and not config.features().get("demo_step_limit_switch", True):
        raise HTTPException(status_code=403, detail="The demo step-limit switch is turned off.")
    session.demo_step_limit = body.demo_step_limit
    return {"demo_step_limit": session.demo_step_limit, "step_limit": session.context().step_limit}


async def _run(session: Session, kind: str, coro_factory) -> JSONResponse:
    try:
        runner = get_runner()
    except MissingApiKey as exc:
        return JSONResponse({"error": str(exc)}, status_code=503)
    async with session.lock:
        try:
            result: TurnResult = await coro_factory(runner)
        except Exception:
            log.exception("Agent run failed")
            return JSONResponse({"error": _errors()["llm_unavailable"]}, status_code=502)
    write_trace(result, session.context(), kind)
    return JSONResponse(result.as_dict())


@app.post("/api/chat")
async def chat(body: ChatIn, request: Request) -> JSONResponse:
    session = _session(request)
    if "r" in _runner and await _runner["r"].pending_approval(session.context()):
        return JSONResponse({"error": "Please approve or reject the pending action first."}, status_code=409)
    return await _run(session, "turn", lambda r: r.send(session.context(), body.message.strip()))


@app.post("/api/decision")
async def decision(body: DecisionIn, request: Request) -> JSONResponse:
    session = _session(request)
    pending = await _runner["r"].pending_approval(session.context()) if "r" in _runner else None
    if not pending or pending.get("approval_id") != body.approval_id:
        return JSONResponse({"error": _errors()["no_pending_approval"]}, status_code=409)
    return await _run(session, "decision", lambda r: r.resume(session.context(), body.approval_id, body.approved))


@app.post("/api/reset-demo-data")
def reset_demo_data() -> dict:
    changed = store.reset()
    return {"ok": True, "message": "Demo data reset to the seed file." if changed else "Demo data was already at the seed values."}


@app.get("/api/staff/bookings")
def staff_bookings() -> list[dict]:
    if not config.features().get("staff_page", True):
        raise HTTPException(status_code=404)
    return [booking_view(store, g, include_internal=True) for g in store.guests()]
