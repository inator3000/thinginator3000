"""A Thing's History: its history entries and its done maintenance entries,
newest first, in one feed.

A done maintenance entry stands where the history entry that recorded it done
stood (a ``maintenance_done``, or a ``maintenance_added`` with a done day),
and that history entry is left out while the entry is done: the entry says it
itself, with its notes and cost. One that was planned again or deleted is no
longer in the feed, and the history entry that recorded it done shows again.
An entry no such history entry names (an import writes none) stands at the
moment it was stored.

That moment is held within the day the entry was done, on the UTC clock and
from 14 hours before it (the earliest time zone's midnight): an entry logged
for a past day stands at the end of that day (UTC), one logged on its day at
the moment it was logged, in UTC and east of it. West of UTC an entry logged
on its day after UTC midnight (a UTC-5 evening after 19:00) stands at the end
of the UTC day, up to 12 hours early. The day ends at UTC midnight on purpose:
the window cannot tell such an evening from the next morning further east,
and "broke yesterday" logged this morning in Kyiv must stand with yesterday,
not among this morning's entries. Its edits do not move it.

Both kinds are ordered by ``(moment, id)``, newest first; a page's cursor is
its last item's pair, and the next page is what comes strictly after it in
either kind, so entries on a tied moment are neither repeated nor skipped.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from inator_backend_kit.context import OperationContext
from inator_backend_kit.pagination import apply_keyset
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.cursors import BindableCursorCodec
from app.application.maintenance.queries import entry_out
from app.application.things import presenters
from app.application.things.queries import get_owned_thing
from app.contracts.history import MAINTENANCE_RECORD, HistoryKind
from db.models import Thing, ThingClass, ThingEvent, ThingMaintenance

EVENT_CURSOR = BindableCursorCodec(
    namespace="thinginator.thing-events", sort="created_desc", key_types=(datetime, UUID)
)
# Where the day a date names can begin, before UTC midnight.
EARLIEST_ZONE = timedelta(hours=14)
# The history entries that record an entry done.
DONE_TYPES = ("maintenance_done", "maintenance_added")
MAINTENANCE_PREFIX = "maintenance"


def _utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def held_within(moment: datetime, day: date) -> datetime:
    """``moment`` held within ``day``: from 14 hours before its UTC midnight
    to the end of it (UTC, also for a day west of UTC; see the module)."""

    start = datetime.combine(day, time.min, UTC)
    end = start + timedelta(days=1) - timedelta(microseconds=1)
    return min(max(_utc(moment), start - EARLIEST_ZONE), end)


def _named_entry(event: ThingEvent) -> str | None:
    named = (event.payload or {}).get("maintenance")
    return str(named.get("id")) if isinstance(named, dict) and named.get("id") else None


def _records_done(event: ThingEvent) -> bool:
    if event.event_type == "maintenance_done":
        return True
    return (
        event.event_type == "maintenance_added" and (event.payload or {}).get("done_on") is not None
    )


async def _done_entries(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID
) -> tuple[list[tuple[datetime, UUID, ThingMaintenance]], set[UUID]]:
    """The Thing's done entries with where each stands, and the history
    entries they stand for."""

    entries = (
        (
            await db.execute(
                select(ThingMaintenance).where(
                    ThingMaintenance.workspace_id == workspace_id,
                    ThingMaintenance.thing_id == thing_id,
                    ThingMaintenance.done_on.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if not entries:
        return [], set()
    done = {str(entry.id): entry for entry in entries}
    recorded: dict[str, datetime] = {}
    replaced: set[UUID] = set()
    for row in (
        await db.execute(
            select(ThingEvent).where(
                ThingEvent.workspace_id == workspace_id,
                ThingEvent.thing_id == thing_id,
                ThingEvent.event_type.in_(DONE_TYPES),
            )
        )
    ).scalars():
        named = _named_entry(row)
        if named not in done or not _records_done(row):
            continue
        replaced.add(row.id)
        at = _utc(row.created_at)
        # Done, planned again and done again: it stands where it was done last.
        if named not in recorded or at > recorded[named]:
            recorded[named] = at
    placed = [
        (held_within(recorded.get(key, entry.created_at), entry.done_on), entry.id, entry)
        for key, entry in done.items()
    ]
    return placed, replaced


def _after(position: tuple[datetime, UUID] | None, at: datetime, entry_id: UUID) -> bool:
    """Whether ``(at, entry_id)`` comes after the cursor's position, newest first."""

    return position is None or (at, entry_id) < (_utc(position[0]), position[1])


async def list_history(
    thing_id: UUID,
    limit: int,
    cursor: str | None,
    kind: HistoryKind,
    workspace: OperationContext,
    db: AsyncSession,
) -> dict:
    workspace_id = workspace.workspace_id
    await get_owned_thing(db, workspace_id, thing_id)
    # The whole feed's cursors are bound to the Thing alone, as before it had
    # a filter; a filtered one's to its filter too.
    query: dict = {"thing_id": thing_id} | ({} if kind == "all" else {"kind": kind})
    position = EVENT_CURSOR.decode(cursor, query=query) if cursor else None

    placed, replaced = await _done_entries(db, workspace_id, thing_id)
    entries = [] if kind == "changes" else placed
    statement = select(ThingEvent).where(
        ThingEvent.workspace_id == workspace_id, ThingEvent.thing_id == thing_id
    )
    if replaced:
        statement = statement.where(ThingEvent.id.not_in(replaced))
    about_maintenance = ThingEvent.event_type.startswith(MAINTENANCE_PREFIX, autoescape=True)
    if kind == "maintenance":
        statement = statement.where(about_maintenance)
    elif kind == "changes":
        statement = statement.where(~about_maintenance)
    events = (
        (
            await db.execute(
                apply_keyset(
                    statement,
                    columns=(ThingEvent.created_at, ThingEvent.id),
                    values=position,
                    page_size=limit,
                    direction="desc",
                )
            )
        )
        .scalars()
        .all()
    )
    rows: list[tuple[datetime, UUID, ThingEvent | ThingMaintenance]] = [
        (_utc(event.created_at), event.id, event) for event in events
    ]
    rows += [
        (at, entry_id, entry) for at, entry_id, entry in entries if _after(position, at, entry_id)
    ]
    rows.sort(key=lambda row: (row[0], row[1]), reverse=True)
    page = rows[:limit]
    has_more = len(rows) > limit
    next_cursor = None
    if has_more and page:
        at, last_id, _row = page[-1]
        next_cursor = EVENT_CURSOR.encode(at, UUID(str(last_id)), query=query)

    shown_events = [row for _at, _id, row in page if isinstance(row, ThingEvent)]
    # The Things and classes the page's entries link to that are still here:
    # one lookup each for the page, so History links those and names the rest.
    present = await _present(
        db,
        Thing,
        workspace_id,
        set().union(*(presenters.linked_thing_ids(event) for event in shown_events)),
    )
    present_classes = await _present(
        db,
        ThingClass,
        workspace_id,
        set().union(*(presenters.linked_class_ids(event) for event in shown_events)),
    )
    return {
        "items": [
            presenters.event_out(row, present, present_classes) | {"maintenance": None}
            if isinstance(row, ThingEvent)
            else _entry_item(row, at)
            for at, _id, row in page
        ],
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


async def _present(
    db: AsyncSession, model: type[Thing | ThingClass], workspace_id: UUID, named: set[UUID]
) -> set[UUID]:
    """Of the ``named`` rows of ``model``, those still in the workspace."""

    if not named:
        return set()
    found = await db.execute(
        select(model.id).where(model.workspace_id == workspace_id, model.id.in_(named))
    )
    return set(found.scalars())


def _entry_item(entry: ThingMaintenance, at: datetime) -> dict:
    return {
        "id": entry.id,
        "thing_id": entry.thing_id,
        "event_type": MAINTENANCE_RECORD,
        "payload": {},
        "save_id": None,
        "created_by_id": entry.created_by_id,
        "created_at": at,
        "linkable_thing_ids": [],
        "linkable_class_ids": [],
        "maintenance": entry_out(entry),
    }
