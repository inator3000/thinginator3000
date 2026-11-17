"""When a repeating maintenance series' next occurrence falls.

``every`` ``unit``s after a day: a month or a year that lacks the day falls on
its last day (Jan 31 + 1 month is Feb 28, Feb 29 + 1 year is Feb 28).

A series counts either from the day its occurrence was done (``done``), or in
slots of its own calendar counted from ``starts_on`` (``calendar``): each slot
is measured from ``starts_on`` itself, never from the slot before, so month
ends do not drift (Jan 31, Feb 28, Mar 31).
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from inator_backend_kit.datetimes import BOUNDED_DATE_MAX

UNITS = ("day", "week", "month", "year")
ANCHORS = ("done", "calendar")


def shifted(day: date, count: int, unit: str) -> date | None:
    """``count`` ``unit``s after ``day``; ``None`` past the last day a date holds."""

    if unit in ("day", "week"):
        days = count * (7 if unit == "week" else 1)
        if days > (BOUNDED_DATE_MAX - day).days:
            return None
        return day + timedelta(days=days)
    months = count * (12 if unit == "year" else 1)
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    if year > BOUNDED_DATE_MAX.year:
        return None
    last = calendar.monthrange(year, month + 1)[1]
    found = date(year, month + 1, min(day.day, last))
    return found if found <= BOUNDED_DATE_MAX else None


def _calendar_slot(starts_on: date, every: int, unit: str, after: date) -> date | None:
    """The first slot ``starts_on + k·every·unit`` (k ≥ 1) strictly after ``after``."""

    if unit in ("day", "week"):
        step = every * (7 if unit == "week" else 1)
        k = max(1, (after - starts_on).days // step + 1)
    else:
        months = every * (12 if unit == "year" else 1)
        apart = (after.year - starts_on.year) * 12 + after.month - starts_on.month
        # One slot early at most: a clamped month end may still be on or before ``after``.
        k = max(1, apart // months)
    while True:
        slot = shifted(starts_on, k * every, unit)
        if slot is None or slot > after:
            return slot
        k += 1


def next_on(
    *,
    every: int,
    unit: str,
    anchor: str,
    starts_on: date,
    scheduled_on: date | None,
    closed_on: date,
) -> date | None:
    """The next occurrence's day after one closed (done or skipped) on
    ``closed_on`` that was planned for ``scheduled_on``; ``None`` when it would
    fall past the last day a date holds."""

    if unit not in UNITS or anchor not in ANCHORS or every < 1:
        raise ValueError(f"not a repeat rule: every {every} {unit} from {anchor}")
    if anchor == "done":
        return shifted(closed_on, every, unit)
    after = max(closed_on, scheduled_on) if scheduled_on is not None else closed_on
    return _calendar_slot(starts_on, every, unit, after)
