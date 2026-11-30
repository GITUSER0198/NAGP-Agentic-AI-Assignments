"""MCP server rules: identity, approval enforcement, booking validation, checklist visibility."""

import time
from datetime import datetime

from concierge.context import (
    APPROVAL_ID_HEADER,
    APPROVAL_TOKEN_HEADER,
    CONTEXT_HEADER,
    PREVIEW_HEADER,
    approval_token,
    context_headers,
)
from concierge.mcp_server import service
from concierge.mcp_server.server import dispatch

NOW = datetime(2026, 11, 28, 10, 0)
DHRUV = {"guest_id": "G-1001", "room": "305", "session_id": "s1"}


def test_missing_context_is_rejected(store):
    result = dispatch(store, "get_my_booking", {}, {})
    assert result["error_code"] == "UNAUTHENTICATED"


def test_tampered_context_is_rejected(store, dhruv):
    headers = context_headers(dhruv)
    headers[CONTEXT_HEADER] = context_headers(dhruv.__class__("G-1002", "204", "s", 5))[CONTEXT_HEADER]
    assert dispatch(store, "get_my_booking", {}, headers)["error_code"] == "UNAUTHENTICATED"


def test_expired_context_is_rejected(store, dhruv, monkeypatch):
    headers = context_headers(dhruv)
    monkeypatch.setattr(time, "time", lambda: 10**10)
    assert dispatch(store, "get_my_booking", {}, headers)["error_code"] == "UNAUTHENTICATED"


def test_own_booking_by_explicit_room_is_allowed(store, dhruv):
    result = dispatch(store, "get_my_booking", {"room": "Room 305"}, context_headers(dhruv))
    assert result["ok"] and result["booking"]["guest_name"] == "Dhruv Goel"


def test_other_room_is_blocked(store, dhruv):
    result = dispatch(store, "get_my_booking", {"room": "204"}, context_headers(dhruv))
    assert result["error_code"] == "CONTEXT_MISMATCH"


def test_guest_view_hides_internal_items(store, dhruv):
    booking = dispatch(store, "get_my_booking", {}, context_headers(dhruv))["booking"]
    items = booking["upcoming_checklist"]["items"]
    assert "Return your key card at the front desk" in items
    assert not any("Minibar" in i or "deposit" in i.lower() for i in items)
    assert "checklists" not in booking and "guest_id" not in booking


def test_staff_view_includes_internal_items(store):
    view = service.booking_view(store, store.find_guest("G-1001"), include_internal=True)
    visibilities = {i["visibility"] for i in view["checklists"]["checkout"]}
    assert visibilities == {"guest", "internal"}


def test_write_without_approval_token_is_refused(store, dhruv):
    result = dispatch(store, "request_checkout", {"when": "tomorrow 7 am"}, context_headers(dhruv))
    assert result["error_code"] == "APPROVAL_REQUIRED"
    assert store.find_guest("G-1001").get("scheduled_checkout") is None


def test_token_for_different_args_is_refused(store, dhruv):
    headers = context_headers(dhruv)
    headers[APPROVAL_ID_HEADER] = "dg-apr-1"
    headers[APPROVAL_TOKEN_HEADER] = approval_token("dg-apr-1", "request_checkout", "G-1001", {"when": "now"})
    result = dispatch(store, "request_checkout", {"when": "tomorrow 7 am"}, headers)
    assert result["error_code"] == "APPROVAL_REQUIRED"


def test_preview_never_writes(store, dhruv):
    headers = {**context_headers(dhruv), PREVIEW_HEADER: "1"}
    result = dispatch(store, "request_checkout", {"when": "tomorrow 7 am"}, headers)
    assert result["ok"] and result["preview"] and result["when_display"] == "Sun 29 Nov 2026, 7:00 AM"
    assert not store.state_file.exists()


def test_checkout_before_arrival_is_refused(store):
    kabir = {"guest_id": "G-1003", "room": "112", "session_id": "s"}
    r = service.request_change(store, kabir, "checkout", "now", preview=True, approved=False, now=NOW)
    assert r["error_code"] == "INVALID_STATE"


def test_checked_out_guest_cannot_check_in(store):
    meera = {"guest_id": "G-1004", "room": "410", "session_id": "s"}
    r = service.request_change(store, meera, "check_in", "now", preview=True, approved=False, now=NOW)
    assert r["error_code"] == "INVALID_STATE"


def test_checkout_outside_stay_is_refused(store):
    r = service.request_change(store, DHRUV, "checkout", "2026-12-20 9 am", preview=True, approved=False, now=NOW)
    assert r["error_code"] == "OUTSIDE_STAY"


def test_past_time_is_refused(store):
    r = service.request_change(store, DHRUV, "checkout", "today 7 am", preview=True, approved=False, now=NOW)
    assert r["error_code"] == "INVALID_TIME"


def test_unreadable_time_is_a_clear_error(store):
    r = service.request_change(store, DHRUV, "checkout", "whenever", preview=True, approved=False, now=NOW)
    assert r["error_code"] == "INVALID_TIME" and "Try" in r["message"]


def test_checkout_now_marks_checked_out(store):
    r = service.request_change(store, DHRUV, "checkout", "now", preview=False, approved=True, now=NOW)
    assert r["ok"] and r["booking"]["status"] == "checked-out"


def test_unknown_guest_is_not_found(store):
    ghost = {"guest_id": "G-9999", "room": "999", "session_id": "s"}
    assert service.get_my_booking(store, ghost)["error_code"] == "NOT_FOUND"


def test_reset_restores_seed(store):
    service.request_change(store, DHRUV, "checkout", "now", preview=False, approved=True, now=NOW)
    assert store.reset() is True
    assert store.find_guest("G-1001")["status"] == "checked-in"
