"""What "due" and "overdue" mean for maintenance, in one place: the
dashboard's Maintenance due card, the `/maintenance` page's Upcoming and the
search's ``maintenance:`` terms read them from here.

An entry is open while nobody has done or skipped it. An open one is due
when its day is at most ``AHEAD_DAYS`` ahead (the overdue ones included, an
undated one never), overdue when its day has passed.
"""

from __future__ import annotations

from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, select

from db.models import Thing, ThingMaintenance

# How far ahead an open entry counts as due.
AHEAD_DAYS = 30

OPEN: tuple[ColumnElement[bool], ...] = (
    ThingMaintenance.done_on.is_(None),
    ThingMaintenance.skipped_on.is_(None),
)


def due_by(today: date) -> ColumnElement[bool]:
    """An entry's day is at most ``AHEAD_DAYS`` after ``today`` (or passed)."""

    return ThingMaintenance.scheduled_on <= today + timedelta(days=AHEAD_DAYS)


def overdue_on(today: date) -> ColumnElement[bool]:
    """An entry's day is before ``today``."""

    return ThingMaintenance.scheduled_on < today


def thing_has_open(workspace_id: UUID, *where: ColumnElement[bool]) -> ColumnElement[bool]:
    """``Thing`` has an open entry that also meets ``where``."""

    return Thing.id.in_(
        select(ThingMaintenance.thing_id).where(
            ThingMaintenance.workspace_id == workspace_id, *OPEN, *where
        )
    )
