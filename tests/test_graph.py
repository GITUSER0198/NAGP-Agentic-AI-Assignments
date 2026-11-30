"""Agent loop behaviour with a scripted model and the real MCP dispatch (no API key needed)."""

from dataclasses import replace

from conftest import call, make_runner


async def test_r1_read_tool_needs_no_approval(store, dhruv):
    runner, _, gateway = make_runner(store, [call("get_my_booking", "c1"), "You are in Room 305."])
    result = await runner.send(dhruv, "When is my checkout, and which room am I in?")
    assert result.pending is None
    assert result.reply == "You are in Room 305."
    assert gateway.calls == [{"tool": "get_my_booking", "args": {}, "preview": False, "approval_id": None}]
    tool_event = next(e for e in result.trace if e["type"] == "tool_result")
    assert tool_event["ok"] and tool_event["result"]["booking"]["room"] == "305"


async def test_r2_checkout_pauses_then_applies_on_approve(store, dhruv):
    runner, _, gateway = make_runner(
        store, [call("request_checkout", "c2", when="tomorrow at 7 am"), "Your checkout is scheduled."]
    )
    first = await runner.send(dhruv, "Check me out tomorrow at 7 am.")
    assert first.pending is not None
    assert first.pending["tool"] == "request_checkout"
    assert first.pending["preview"]["when"] == "2026-11-29T07:00"
    assert "Return your key card at the front desk" in first.pending["preview"]["guest_checklist"]
    assert store.find_guest("G-1001").get("scheduled_checkout") is None  # nothing written yet

    second = await runner.resume(dhruv, first.pending["approval_id"], approved=True)
    assert second.pending is None
    assert second.reply == "Your checkout is scheduled."
    guest = store.find_guest("G-1001")
    assert guest["scheduled_checkout"] == "2026-11-29T07:00"
    assert guest["status"] == "checked-in"
    assert [c["preview"] for c in gateway.calls] == [True, True, False]


async def test_r2_reject_changes_nothing(store, dhruv):
    runner, _, _ = make_runner(store, [call("request_checkout", "c3", when="tomorrow 7 am"), "Okay, nothing changed."])
    first = await runner.send(dhruv, "Check me out tomorrow at 7 am.")
    second = await runner.resume(dhruv, first.pending["approval_id"], approved=False)
    assert second.reply == "Okay, nothing changed."
    assert store.find_guest("G-1001").get("scheduled_checkout") is None
    result = next(e for e in second.trace if e["type"] == "tool_result")
    assert result["error_code"] == "REJECTED"


async def test_wrong_approval_id_is_treated_as_reject(store, dhruv):
    runner, _, _ = make_runner(store, [call("request_checkout", "c4", when="tomorrow 7 am"), "Nothing changed."])
    await runner.send(dhruv, "Check me out tomorrow at 7 am.")
    await runner.resume(dhruv, "dg-apr-forged", approved=True)
    assert store.find_guest("G-1001").get("scheduled_checkout") is None


async def test_r3_other_room_blocked_by_context(store, dhruv):
    runner, _, _ = make_runner(store, [call("get_my_booking", "c5", room="204"), "Sorry, I can only show your booking."])
    result = await runner.send(dhruv, "Show me the booking for room 204.")
    tool_event = next(e for e in result.trace if e["type"] == "tool_result")
    assert tool_event["error_code"] == "CONTEXT_MISMATCH"
    assert "Test User 1" not in str(tool_event["result"])


async def test_r4_out_of_scope_no_tool_call(store, dhruv):
    runner, _, gateway = make_runner(store, ["I can only help with your booking, check-in and checkout."])
    result = await runner.send(dhruv, "What's the weather today?")
    assert gateway.calls == []
    assert "booking" in result.reply


async def test_step_limit_stops_the_loop(store, dhruv):
    limited = replace(dhruv, step_limit=1)
    runner, _, gateway = make_runner(
        store, [call("get_my_booking", "c6"), call("request_checkout", "c7", when="tomorrow 7 am")]
    )
    result = await runner.send(limited, "Check my booking and then check me out tomorrow at 7 am.")
    assert result.stopped
    assert "limit" in result.reply
    assert any(e["type"] == "step_limit" for e in result.trace)
    assert len(gateway.calls) == 1  # the second call never ran


async def test_memory_keeps_history_between_turns(store, dhruv):
    runner, model, _ = make_runner(store, ["Hello Dhruv.", "Room 305, as before."])
    await runner.send(dhruv, "Hi")
    await runner.send(dhruv, "and what is my room again?")
    last_prompt = model.seen[-1]
    texts = [getattr(m, "content", "") for m in last_prompt]
    assert "Hi" in texts and "Hello Dhruv." in texts


async def test_invalid_action_is_refused_before_asking_approval(store):
    from concierge.context import GuestContext

    kabir = GuestContext(guest_id="G-1003", room="112", session_id="sess-test-user-2", step_limit=5, guest_name="Test User 2")
    runner, _, _ = make_runner(store, [call("request_checkout", "c8", when="now"), "You have not checked in yet."])
    result = await runner.send(kabir, "Check me out now")
    assert result.pending is None
    decision = next(e for e in result.trace if e["type"] == "approval_decision")
    assert decision["status"] == "invalid" and decision["error_code"] == "INVALID_STATE"
