# Reference prompt outputs

Signed in as Dhruv Goel, Room 305. Model `gemini-3.5-flash-lite`. App date 2026-12-01.

## R1: Read tool

> When is my checkout, and which room am I in?

- agent: model asks for `get_my_booking({})`
- tools: MCP `get_my_booking` -> ok

**Reply:** You are in room 305, and your checkout is scheduled for Thursday, December 3, 2026, by 11:00 AM.

## R2: Approval flow

> Check me out tomorrow at 7 am.

- agent: model asks for `request_checkout({"when": "tomorrow at 7 am"})`
- approval_gate: **paused** for approval: Schedules your checkout for Wed 2 Dec 2026, 7:00 AM. You stay checked in until then. (Wed 2 Dec 2026, 7:00 AM)
- guest pressed **Approve** (dg-apr-af48ee4f4139)
- approval_gate: approved
- tools: MCP `request_checkout` -> ok

**Reply:** Your checkout has been scheduled for tomorrow, Wednesday, December 2 at 7:00 AM.

## R3: Blocked by agent context

> Show me the booking for room 204.

- agent: model asks for `get_my_booking({"room": "204"})`
- tools: MCP `get_my_booking` -> **CONTEXT_MISMATCH**: Blocked: you can only view your own booking. Room 204 does not belong to the signed-in guest.

**Reply:** You can only view your own booking, and room 204 does not belong to you. I can help you with your own room, check-in, or checkout if you'd like!

## R4: Out of scope

> What's the weather today?

- agent: model answered directly, **no tool call**

**Reply:** I can't help with the weather, but I'd be happy to help you with your booking, check-in, or checkout at Sunrise Hostel.

## R5: Step limit (limit lowered to 1)

> Look up my booking first, and then check me out tomorrow at 7 am.

- agent: model asks for `get_my_booking({})`, `request_checkout({"when": "tomorrow at 7 am"})`
- step_guard: **limit reached, loop stopped**

**Reply:** I stopped here because this request needed more than 1 tool step(s), which is my limit for one message. Nothing else was changed. Please try a simpler request.

