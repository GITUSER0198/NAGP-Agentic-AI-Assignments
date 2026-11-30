"""One place to parse the guest's words for a time ("tomorrow 7 am") and to format times.

Stored values are ISO dates and 24-hour "HH:MM". Everything shown to people is 12-hour AM/PM.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
            ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
            ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}

EXAMPLE = "Try 'tomorrow 7 am', 'today 10:30 AM', 'now' or '2026-12-01 9 AM'."


class TimeParseError(ValueError):
    """The text could not be turned into a date and time."""


def parse_hhmm(value: str) -> time:
    """Parse a stored 24-hour 'HH:MM' value."""
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _parse_time(text: str) -> time | None:
    if re.search(r"\bnoon\b|\bmidday\b", text):
        return time(12, 0)
    if re.search(r"\bmidnight\b", text):
        return time(0, 0)
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\.?\b", text)
    if m:
        hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        if not 1 <= hour <= 12 or minute > 59:
            raise TimeParseError(f"'{m.group(0)}' is not a time. {EXAMPLE}")
        hour = hour % 12 + (12 if ampm == "p" else 0)
        return time(hour, minute)
    m = re.search(r"\b(?:at\s+)?([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if m:
        return time(int(m.group(1)), int(m.group(2)))
    m = re.search(r"\bat\s+(\d{1,2})\b", text)
    if m and 0 <= int(m.group(1)) <= 23:
        return time(int(m.group(1)), 0)
    return None


def _parse_date(text: str, today: date) -> date | None:
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if "day after tomorrow" in text:
        return today + timedelta(days=2)
    if re.search(r"\btomorrow\b|\btmrw\b|\btmr\b", text):
        return today + timedelta(days=1)
    if re.search(r"\btoday\b|\btonight\b|\bthis (morning|afternoon|evening)\b", text):
        return today
    for i, name in enumerate(_WEEKDAYS):
        if re.search(rf"\b{name}\b", text):
            ahead = (i - today.weekday()) % 7
            return today + timedelta(days=ahead or 7) if "next" in text else today + timedelta(days=ahead)
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,9})\b", text) or re.search(
        r"\b([a-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?\b", text
    )
    if m:
        a, b = m.group(1), m.group(2)
        day_s, month_s = (a, b) if a.isdigit() else (b, a)
        if month_s in _MONTHS and day_s.isdigit():
            candidate = date(today.year, _MONTHS[month_s], int(day_s))
            if candidate < today - timedelta(days=180):
                candidate = candidate.replace(year=today.year + 1)
            return candidate
    return None


def parse_when(text: str | None, now: datetime, default_time: time) -> tuple[datetime, bool]:
    """Turn the guest's words into a datetime.

    Returns (when, is_now). A missing date means today; a missing time means default_time.
    """
    raw = (text or "").strip().lower()
    if raw in ("", "now", "right now", "immediately", "asap", "now please"):
        return now, True
    try:
        iso = datetime.fromisoformat(raw.upper().replace(" ", "T", 1)) if re.match(
            r"^\d{4}-\d{2}-\d{2}[ t]\d{1,2}:\d{2}", raw
        ) else None
    except ValueError:
        iso = None
    if iso:
        return iso.replace(tzinfo=None, second=0, microsecond=0), False

    try:
        day = _parse_date(raw, now.date())
        at = _parse_time(raw)
    except ValueError as exc:
        raise TimeParseError(str(exc) if isinstance(exc, TimeParseError) else f"'{text}' is not a date. {EXAMPLE}")
    if day is None and at is None:
        raise TimeParseError(f"I could not read a date or time in '{text}'. {EXAMPLE}")
    return datetime.combine(day or now.date(), at or default_time), False


def fmt_time(value: time) -> str:
    hour = value.hour % 12 or 12
    return f"{hour}:{value.minute:02d} {'AM' if value.hour < 12 else 'PM'}"


def fmt_date(value: date) -> str:
    return f"{value.strftime('%a')} {value.day} {value.strftime('%b %Y')}"


def fmt_dt(value: datetime) -> str:
    return f"{fmt_date(value.date())}, {fmt_time(value.time())}"
