from datetime import datetime, time

import pytest

from concierge.timefmt import TimeParseError, fmt_dt, fmt_time, parse_when

NOW = datetime(2026, 11, 28, 10, 0)  # a Saturday
NOON = time(12, 0)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("tomorrow at 7 am", datetime(2026, 11, 29, 7, 0)),
        ("tomorrow 7am", datetime(2026, 11, 29, 7, 0)),
        ("today 9:30 PM", datetime(2026, 11, 28, 21, 30)),
        ("today 21:30", datetime(2026, 11, 28, 21, 30)),
        ("tomorrow", datetime(2026, 11, 29, 12, 0)),
        ("monday 10 am", datetime(2026, 11, 30, 10, 0)),
        ("1 dec 8 am", datetime(2026, 12, 1, 8, 0)),
        ("2026-12-02 9 am", datetime(2026, 12, 2, 9, 0)),
        ("2026-12-02T09:15", datetime(2026, 12, 2, 9, 15)),
        ("at noon", datetime(2026, 11, 28, 12, 0)),
    ],
)
def test_parse_when(text, expected):
    assert parse_when(text, NOW, NOON)[0] == expected


def test_now_words():
    assert parse_when("now", NOW, NOON) == (NOW, True)
    assert parse_when("", NOW, NOON) == (NOW, True)


@pytest.mark.parametrize("text", ["whenever", "13 pm", "the day I feel like"])
def test_bad_input_gives_reason(text):
    with pytest.raises(TimeParseError) as exc:
        parse_when(text, NOW, NOON)
    assert "Try" in str(exc.value)


def test_twelve_hour_display():
    assert fmt_time(time(0, 5)) == "12:05 AM"
    assert fmt_time(time(12, 0)) == "12:00 PM"
    assert fmt_time(time(19, 30)) == "7:30 PM"
    assert fmt_dt(datetime(2026, 11, 29, 7, 0)) == "Sun 29 Nov 2026, 7:00 AM"
