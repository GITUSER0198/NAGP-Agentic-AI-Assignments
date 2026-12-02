"""Booking rules behind the MCP tools.

Every function takes the *verified* guest context (from signed headers), never a guest id
or room chosen by the model. Results are plain dicts: {"ok": True, ...} or
{"ok": False, "error_code": ..., "message": ...}. Nothing here raises for a bad request.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from typing import Any

from concierge import config
from concierge.mcp_server.store import BookingStore
from concierge.timefmt import TimeParseError, fmt_date, fmt_dt, fmt_time, parse_hhmm, parse_when

log = logging.getLogger("dg-sunrise-mcp")

NOW_WINDOW = timedelta(minutes=15)


def _error(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error_code": code, "message": message, **extra}


def _normalise_room(value: str) -> str:
    digits = re.findall(r"\d+", value or "")
    return digits[0] if digits else (value or "").strip()


def checklist_items(store: BookingStore, kind: str, include_internal: bool) -> list[dict[str, str]]:
    items = store.checklists().get(kind, [])
    return [dict(i) for i in items if include_internal or i["visibility"] == "guest"]


def next_step(status: str) -> str | None:
    return {"booked": "check_in", "checked-in": "checkout"}.get(status)


def booking_view(store: BookingStore, guest: dict[str, Any], include_internal: bool = False) -> dict[str, Any]:
    hostel = store.hostel()
    view = {
        "guest_name": guest["name"],
        "room": guest["room"],
        "status": guest["status"],
        "check_in_date": guest["check_in_date"],
        "check_in_display": f"{fmt_date(date.fromisoformat(guest['check_in_date']))}, from "
        f"{fmt_time(parse_hhmm(hostel['standard_check_in_time']))}",
        "checkout_date": guest["checkout_date"],
        "checkout_display": f"{fmt_date(date.fromisoformat(guest['checkout_date']))}, by "
        f"{fmt_time(parse_hhmm(hostel['standard_checkout_time']))}",
        "balance_due": guest.get("balance_due", 0),
    }
    for key in ("scheduled_check_in", "scheduled_checkout", "checked_in_at", "checked_out_at"):
        if guest.get(key):
            view[key] = guest[key]
            view[f"{key}_display"] = fmt_dt(datetime.fromisoformat(guest[key]))
    step = next_step(guest["status"])
    if step:
        view["upcoming_checklist"] = {
            "for": step,
            "items": [i["label"] for i in checklist_items(store, step, include_internal=False)],
        }
    if include_internal:
        view["guest_id"] = guest["guest_id"]
        view["booked_via"] = guest.get("booked_via")
        view["checklists"] = {
            kind: checklist_items(store, kind, include_internal=True) for kind in ("check_in", "checkout")
        }
    return view


def get_my_booking(store: BookingStore, ctx: dict[str, str], room: str = "") -> dict[str, Any]:
    requested = _normalise_room(room)
    if requested and requested != ctx["room"]:
        log.warning(
            "CONTEXT_MISMATCH guest=%s session_room=%s requested_room=%s",
            ctx["guest_id"], ctx["room"], requested,
        )
        return _error(
            "CONTEXT_MISMATCH",
            f"Blocked: you can only view your own booking. Room {requested} does not belong to the "
            "signed-in guest.",
            requested_room=requested,
        )
    guest = store.find_guest(ctx["guest_id"])
    if guest is None or guest["room"] != ctx["room"]:
        return _error("NOT_FOUND", "No booking was found for the signed-in guest.")
    return {"ok": True, "booking": booking_view(store, guest)}


def _plan(store: BookingStore, ctx: dict[str, str], action: str, when: str, now: datetime) -> dict[str, Any]:
    guest = store.find_guest(ctx["guest_id"])
    if guest is None or guest["room"] != ctx["room"]:
        return _error("NOT_FOUND", "No booking was found for the signed-in guest.")
    hostel = store.hostel()
    status = guest["status"]
    start = date.fromisoformat(guest["check_in_date"])
    end = date.fromisoformat(guest["checkout_date"])

    if action == "checkout":
        if status == "booked":
            return _error(
                "INVALID_STATE",
                f"You have not checked in yet, so there is nothing to check out. Your stay starts "
                f"{fmt_date(start)}.",
            )
        if status == "checked-out":
            return _error("INVALID_STATE", "You have already checked out of this booking.")
        default_time = parse_hhmm(hostel["standard_checkout_time"])
    else:
        if status == "checked-in":
            return _error("INVALID_STATE", "You are already checked in.")
        if status == "checked-out":
            return _error("INVALID_STATE", "This booking has already been checked out, so it cannot be checked in.")
        default_time = parse_hhmm(hostel["standard_check_in_time"])

    try:
        when_dt, is_now = parse_when(when, now, default_time)
    except TimeParseError as exc:
        return _error("INVALID_TIME", str(exc))

    if not is_now and when_dt < now - NOW_WINDOW:
        return _error("INVALID_TIME", f"{fmt_dt(when_dt)} is in the past. Please pick a later time.")
    if when_dt - now <= NOW_WINDOW:
        is_now = True
    if when_dt.date() < start or when_dt.date() > end:
        return _error(
            "OUTSIDE_STAY",
            f"{fmt_dt(when_dt)} is outside your stay ({fmt_date(start)} to {fmt_date(end)}).",
        )

    kind = "checkout" if action == "checkout" else "check_in"
    if is_now:
        effect = "Checks you out now." if action == "checkout" else "Checks you in now."
    else:
        effect = (
            f"Schedules your checkout for {fmt_dt(when_dt)}. You stay checked in until then."
            if action == "checkout"
            else f"Records your arrival for {fmt_dt(when_dt)}."
        )
    return {
        "ok": True,
        "action": action,
        "guest_name": guest["name"],
        "room": guest["room"],
        "when": when_dt.isoformat(timespec="minutes"),
        "when_display": fmt_dt(when_dt),
        "is_now": is_now,
        "effect": effect,
        "guest_checklist": [i["label"] for i in checklist_items(store, kind, include_internal=False)],
        "balance_due": guest.get("balance_due", 0),
    }


def request_change(
    store: BookingStore,
    ctx: dict[str, str],
    action: str,
    when: str,
    *,
    preview: bool,
    approved: bool,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Validate a check-in or checkout. Preview never writes; a real call needs approval."""
    plan = _plan(store, ctx, action, when, now or config.now())
    if not plan["ok"] or preview:
        return {**plan, "preview": preview} if plan["ok"] else plan
    if not approved:
        log.warning("APPROVAL_REQUIRED guest=%s action=%s (no valid approval token)", ctx["guest_id"], action)
        return _error("APPROVAL_REQUIRED", "This action needs the guest's approval first. Nothing was changed.")

    if action == "checkout":
        changes = (
            {"status": "checked-out", "checked_out_at": plan["when"], "scheduled_checkout": None}
            if plan["is_now"]
            else {"scheduled_checkout": plan["when"]}
        )
        done = (
            f"Checked out at {plan['when_display']}."
            if plan["is_now"]
            else f"Checkout scheduled for {plan['when_display']}. You stay checked in until then."
        )
    else:
        changes = (
            {"status": "checked-in", "checked_in_at": plan["when"], "scheduled_check_in": None}
            if plan["is_now"]
            else {"scheduled_check_in": plan["when"]}
        )
        done = (
            f"Checked in at {plan['when_display']}."
            if plan["is_now"]
            else f"Arrival recorded for {plan['when_display']}."
        )
    updated = store.update_guest(ctx["guest_id"], changes)
    log.info("APPLIED guest=%s action=%s when=%s", ctx["guest_id"], action, plan["when"])
    return {"ok": True, "done": done, "booking": booking_view(store, updated)}
