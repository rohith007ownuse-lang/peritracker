"""Campus clock helpers.

Availability and timetables are expressed in campus local time. The server
stores everything in UTC, so we keep one offset here (default IST) and derive
the weekday/minute pair used by "free now" and timetable lookups.
"""
import os
from datetime import datetime, timedelta, timezone

CAMPUS_TZ_OFFSET_MIN = int(os.environ.get("SPIDER_TZ_OFFSET_MIN", "330"))
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def campus_now() -> datetime:
    """Wall-clock time on campus, still tz-aware (fixed offset, no DST)."""
    return datetime.now(timezone.utc) + timedelta(minutes=CAMPUS_TZ_OFFSET_MIN)


def campus_clock() -> tuple[int, int]:
    """(weekday 0=Monday, minutes since midnight) in campus time."""
    now = campus_now()
    return now.weekday(), now.hour * 60 + now.minute


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def slot_dict(row) -> dict:
    return {
        "id": row["id"],
        "weekday": row["weekday"],
        "day": DAYS[row["weekday"]],
        "start_min": row["start_min"],
        "end_min": row["end_min"],
        "start": hhmm(row["start_min"]),
        "end": hhmm(row["end_min"]),
        "room": row["room"],
    }


def availability_for(c, faculty_id: int) -> list[dict]:
    rows = c.execute(
        "SELECT * FROM availability WHERE faculty_id = ? ORDER BY weekday, start_min",
        (faculty_id,),
    ).fetchall()
    return [slot_dict(r) for r in rows]


def free_now(slots: list[dict]) -> dict | None:
    """Return the slot covering the current campus minute, if any."""
    weekday, minute = campus_clock()
    for slot in slots:
        if slot["weekday"] == weekday and slot["start_min"] <= minute < slot["end_min"]:
            return slot
    return None


def minutes_until_free(slots: list[dict], limit_days: int = 7) -> dict | None:
    """Next upcoming consultation window within a week (used by the assistant)."""
    weekday, minute = campus_clock()
    best = None
    for slot in slots:
        delta_days = (slot["weekday"] - weekday) % 7
        if delta_days == 0 and slot["start_min"] <= minute:
            delta_days = 7
        wait = delta_days * 24 * 60 + (slot["start_min"] - minute)
        if delta_days <= limit_days and (best is None or wait < best[0]):
            best = (wait, slot)
    if not best:
        return None
    return {"slot": best[1], "wait_minutes": best[0]}
