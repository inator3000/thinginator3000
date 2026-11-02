"""maintenance records: Homebox maintenance history entries become maintenance entries

Revision ID: 0014_maintenance_records
Revises: 0013_maintenance
Create Date: 2026-11-02 21:00:00.000000

Until 0013 a Homebox import recorded each maintenance entry as a
``maintenance`` history entry (payload ``name``, ``description``, ``cost``,
``currency``, ``date``, ``scheduled``, ``source``; the same since the first
import), and a Thinginator export carried those along. Each one whose Thing
still exists becomes a row of ``thing_maintenance`` and the history entry
goes: planned (``scheduled`` true) for its ``date``, else done on its ``date``,
else planned with no day. Homebox kept no other day for a done entry, so a
done one has no planned day. Its text is made to fit an entry (a title of one
line and up to 200 characters, "Maintenance" when it has none; notes up to
20,000), a cost that is not a usable amount is left out, one whose currency is
not an ISO code takes the workspace's. It is written by who wrote the history
entry, then: on the entry's own day at noon UTC (as Homebox imports dated
them), or now if that day is still to come. A history entry whose Thing was deleted,
or whose payload is not an object, stays as it is. Only counts are logged. The
downgrade changes nothing: the entries stay.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op
from inator_backend_kit import uuid7

# revision identifiers, used by Alembic.
revision: str = "0014_maintenance_records"
down_revision: Union[str, Sequence[str], None] = "0013_maintenance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LOGGER = logging.getLogger("alembic.runtime.migration")

PAGE = 500
TITLE_MAX = 200
NOTES_MAX = 20_000
COST_LIMIT = Decimal(10**12)  # Numeric(14, 2)
CENT = Decimal("0.01")
CURRENCY = re.compile(r"[A-Z]{3}")
_LINE_BREAKS = re.compile(r"\s+")
_SURROGATE = re.compile(r"[\ud800-\udfff]")


def _clean(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return _SURROGATE.sub("�", value.replace("\x00", "")).strip()


def _title(value: Any) -> str:
    title = _LINE_BREAKS.sub(" ", _clean(value))[:TITLE_MAX].rstrip()
    return title or "Maintenance"


def _cost(value: Any) -> Decimal | None:
    # ``str`` of anything but a number (None, True, a list) is no Decimal.
    try:
        cost = Decimal(str(value)).quantize(CENT)
    except InvalidOperation, ValueError:
        return None
    return cost if cost.is_finite() and 0 <= cost < COST_LIMIT else None


def _day(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def entry_of(payload: dict, default_currency: str) -> dict:
    """A ``thing_maintenance`` row's values from a ``maintenance`` history entry."""

    day = _day(payload.get("date"))
    # Not scheduled and no day: planned for no day (both stay empty).
    planned = payload.get("scheduled") is True
    cost = _cost(payload.get("cost"))
    named = payload.get("currency")
    currency = named if isinstance(named, str) and CURRENCY.fullmatch(named) else None
    return {
        "title": _title(payload.get("name")),
        "notes": _clean(payload.get("description"))[:NOTES_MAX] or None,
        "cost": cost,
        "currency": (currency or default_currency) if cost is not None else None,
        "scheduled_on": day if planned else None,
        "done_on": None if planned else day,
    }


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    events = sa.table(
        "thing_events",
        sa.column("id", sa.Uuid()),
        sa.column("workspace_id", sa.Uuid()),
        sa.column("thing_id", sa.Uuid()),
        sa.column("event_type", sa.String()),
        sa.column("payload", sa.JSON()),
        sa.column("created_by_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime()),
    )
    things = sa.table("things", sa.column("id", sa.Uuid()), sa.column("workspace_id", sa.Uuid()))
    workspaces = sa.table(
        "workspaces", sa.column("id", sa.Uuid()), sa.column("default_currency", sa.String())
    )
    entries = sa.table(
        "thing_maintenance",
        sa.column("id", sa.Uuid()),
        sa.column("workspace_id", sa.Uuid()),
        sa.column("thing_id", sa.Uuid()),
        sa.column("title", sa.String()),
        sa.column("notes", sa.Text()),
        sa.column("cost", sa.Numeric()),
        sa.column("currency", sa.String()),
        sa.column("scheduled_on", sa.Date()),
        sa.column("done_on", sa.Date()),
        sa.column("created_by_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime()),
        sa.column("updated_at", sa.DateTime()),
    )
    # Only those whose Thing is still in its workspace.
    convertible = (
        sa.select(
            events.c.id,
            events.c.workspace_id,
            events.c.thing_id,
            events.c.payload,
            events.c.created_by_id,
            events.c.created_at,
            workspaces.c.default_currency,
        )
        .join(
            things,
            (things.c.id == events.c.thing_id) & (things.c.workspace_id == events.c.workspace_id),
        )
        .join(workspaces, workspaces.c.id == events.c.workspace_id)
        .where(events.c.event_type == "maintenance")
        .order_by(events.c.id)
    )
    converted = kept = 0
    after = None
    # Homebox imports dated each entry on its own day, a planned one's in the
    # future: an entry is not written later than now.
    now = datetime.now(UTC)
    while True:
        page = convertible if after is None else convertible.where(events.c.id > after)
        rows = bind.execute(page.limit(PAGE)).all()
        if not rows:
            break
        after = rows[-1].id
        made, done = [], []
        for row in rows:
            payload = row.payload
            if not isinstance(payload, dict):
                kept += 1
                continue
            made.append(
                {
                    "id": uuid7(),
                    "workspace_id": row.workspace_id,
                    "thing_id": row.thing_id,
                    "created_by_id": row.created_by_id,
                    "created_at": min(row.created_at, now),
                    "updated_at": min(row.created_at, now),
                    **entry_of(payload, row.default_currency),
                }
            )
            done.append(row.id)
        if made:
            bind.execute(entries.insert(), made)
            bind.execute(events.delete().where(events.c.id.in_(done)))
        converted += len(made)
    left = bind.execute(
        sa.select(sa.func.count()).select_from(events).where(events.c.event_type == "maintenance")
    ).scalar_one()
    LOGGER.info(
        "maintenance history entries: %d became maintenance entries, %d kept"
        " (not an object: %d; their thing deleted: %d)",
        converted,
        left,
        kept,
        left - kept,
    )


def downgrade() -> None:
    """Downgrade schema."""
    # The entries stay: 0013's downgrade drops them with their table.
