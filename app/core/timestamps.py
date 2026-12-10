from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

DHAKA_TZ = timezone(timedelta(hours=6))

_TS_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})\+06:00$")
_DATE_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def parse_dhaka_timestamp(value: object) -> datetime:
    """Parse strict YYYY-MM-DDTHH:MM:SS+06:00 timestamp into timezone-aware datetime."""
    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")
    match = _TS_PATTERN.match(value)
    if not match:
        raise ValueError(f"Invalid timestamp format: {value!r}")
    year, month, day, hour, minute, second = (int(g) for g in match.groups())
    return datetime(year, month, day, hour, minute, second, tzinfo=DHAKA_TZ)


def parse_iso_date(value: object) -> date:
    """Parse strict YYYY-MM-DD date string."""
    if not isinstance(value, str):
        raise ValueError("Date must be a string")
    match = _DATE_PATTERN.match(value)
    if not match:
        raise ValueError(f"Invalid date format: {value!r}")
    year, month, day = (int(g) for g in match.groups())
    return date(year, month, day)


def to_dhaka(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=DHAKA_TZ)
    return dt.astimezone(DHAKA_TZ)


def dhaka_date(dt: datetime) -> date:
    return to_dhaka(dt).date()


def dhaka_hour(dt: datetime) -> int:
    return to_dhaka(dt).hour


def whole_minutes_between(earlier: datetime, later: datetime) -> int:
    """Whole minutes, rounded down, from earlier to later."""
    delta_seconds = int((to_dhaka(later) - to_dhaka(earlier)).total_seconds())
    return delta_seconds // 60


def within_window_minutes(past_ts: datetime, current_ts: datetime, window_minutes: int) -> bool:
    """Check if past_ts lies in [current_ts - W, current_ts] (both ends included)."""
    delta_seconds = (to_dhaka(current_ts) - to_dhaka(past_ts)).total_seconds()
    return 0 <= delta_seconds <= window_minutes * 60
