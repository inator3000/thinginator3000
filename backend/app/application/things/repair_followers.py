"""Fields that lag behind what they follow: which, and what proves it.

Before a purchase, a default or a hidden block reached the fields that follow
them (``follow``), such a field kept its old value until its source changed
again. ``plan`` lists every following field that holds another value than its
source has on the Thing and is not marked as set by hand there.

**What is certain.** The Thing was made here and is no copy, so a value set by
hand would carry its mark; and the field holds a value its History, or one of
its purchases, says the source had before. A copy (a duplicate, a part split
off, an imported Thing) may have lost the mark, so there the field must hold
what its source held as the Thing was made: it was in step, and a change by
hand since would be marked. The rest is listed with the reason: an empty field
that began to follow later stays empty until it is filled, and one whose
source is empty may hold its default.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.batches import batches
from app.application.classes import follow
from app.application.classes.values import number_text
from app.application.row_ids import made_at
from app.application.things.purchases import stamp, unit_price
from db.models import ThingEvent, ThingPurchase

TOGETHER = timedelta(seconds=5)
# The entries a Thing's life here begins with; a copy may have lost the mark.
COPIED = ("duplicated", "split_from", "imported")
REASONS = {
    "empty": "it is empty: it may have begun to follow later, and nothing filled it since",
    "source_empty": "what it follows is empty now: it would be emptied",
    "copied": "the thing is a copy or came with an import, and may have lost the mark "
    "of a value set by hand",
    "no_proof": "its History does not say that what it follows had this value before",
}


@dataclass
class FollowLine:
    lag: follow.Lag
    # None: certain.
    reason: str | None

    @property
    def key(self) -> str:
        """How the command names it (``--also``)."""

        return f"{self.lag.thing.id}:{self.lag.item.id}"


def _uuid_time(entry: ThingEvent | ThingPurchase) -> datetime:
    return made_at(entry.id) or stamp(entry.created_at)


def _text(value: object, number: bool) -> str | None:
    """An entry's value as a follower holds it."""

    if value is None or value == "":
        return None
    return number_text(Decimal(str(value))) if number else str(value)


def _purchase_values(entry: ThingEvent, column: str) -> Iterator[object]:
    """What ``column`` read as by the purchase an entry names: before, after."""

    after = dict((entry.payload or {}).get("purchase") or {})
    changes = (entry.payload or {}).get("changes") or {}
    before = {**after, **{key: change["from"] for key, change in changes.items()}}
    for ref in (before, after):
        if column == "price":
            total = ref.get("total")
            if total is not None:
                yield unit_price(Decimal(str(total)), int(ref.get("quantity") or 1))
        elif column in ref:
            yield ref[column]


def _changed_from_to(entry: ThingEvent, lag: follow.Lag) -> dict | None:
    """The entry's own change of what the field follows, if it says one."""

    payload = entry.payload or {}
    column = lag.item.follows_column
    if column is None:
        return _field_change(entry, lag.source_class, lag.source_item)
    if entry.event_type == "updated":
        return (payload.get("changes") or {}).get(column)
    if column == "quantity" and entry.event_type in ("purchase_added", "split_into"):
        return payload.get("quantity")
    return None


def _field_change(entry: ThingEvent, cls, item) -> dict | None:
    if entry.event_type != "fields_changed" or cls is None:
        return None
    for change in (entry.payload or {}).get("changes") or ():
        named = change.get("class") or {}
        if change.get("field") == item.name and str(named.get("id")) == str(cls.id):
            return change
    return None


def _had(lag: follow.Lag, events: list[ThingEvent], rows: list[ThingPurchase]) -> set[str]:
    """Every value the source is known to have had on the Thing."""

    number = lag.item.field_type == "number"
    column = lag.item.follows_column
    found: list[object] = []
    for entry in events:
        change = _changed_from_to(entry, lag)
        if change is not None:
            found += [change.get("from"), change.get("to")]
        if column is not None and entry.event_type.startswith("purchase_"):
            found += _purchase_values(entry, column)
    if column == "price":
        found += [unit_price(row.total, row.quantity) for row in rows]
    elif column in ("purchased_at", "vendor", "link", "currency"):
        found += [getattr(row, column) for row in rows]
    return {text for value in found if (text := _text(value, number)) is not None}


def _as_it_came(
    lag: follow.Lag, came: ThingEvent, events: list[ThingEvent], rows: list[ThingPurchase]
) -> str | None:
    """What the source held as the copy was made; None where nothing says."""

    number = lag.item.field_type == "number"
    column = lag.item.follows_column
    since = [entry for entry in events if entry.id.int > came.id.int]
    for entry in since:
        change = _changed_from_to(entry, lag)
        if change is not None:
            return _text(change.get("from"), number)
        if column in ("quantity", None) or not entry.event_type.startswith("purchase_"):
            continue
        # The purchase it was made with, as it was before the first change.
        first = [row for row in rows if row.id.int < came.id.int] or [
            row for row in rows if abs(_uuid_time(row) - _uuid_time(came)) <= TOGETHER
        ]
        named = ((entry.payload or {}).get("purchase") or {}).get("id")
        if entry.event_type != "purchase_added" and (
            not first or [str(row.id) for row in first] == [named]
        ):
            return _text(next(_purchase_values(entry, column), None), number)
        if len(first) != 1 or any(
            other.event_type == "purchase_updated"
            and ((other.payload or {}).get("purchase") or {}).get("id") == str(first[0].id)
            for other in since
        ):
            return None
        [row] = first
        value = (
            unit_price(row.total, row.quantity) if column == "price" else getattr(row, column, None)
        )
        return _text(value, number)
    return None


def _reason(lag: follow.Lag, events: list[ThingEvent], rows: list[ThingPurchase]) -> str | None:
    if lag.old is None:
        return "empty"
    if lag.new is None:
        return "source_empty"
    came = [
        entry
        for entry in events
        if entry.event_type in COPIED
        or (entry.event_type == "created" and (entry.payload or {}).get("source"))
    ]
    written = [
        change
        for entry in events
        if (change := _field_change(entry, lag.cls, lag.item)) is not None
    ]
    # The last write its History knows is not what it holds: an entry is gone.
    if written and written[-1].get("to") != lag.old.text:
        return "no_proof"
    if came:
        return None if _as_it_came(lag, came[-1], events, rows) == lag.old.text else "copied"
    if not any(entry.event_type == "created" for entry in events):
        return "no_proof"
    return None if lag.old.text in _had(lag, events, rows) else "no_proof"


async def plan(db: AsyncSession, workspace_id: UUID) -> list[FollowLine]:
    lags = await follow.lagging(db, workspace_id)
    thing_ids = {lag.thing.id for lag in lags}
    events = await _by_thing(db, workspace_id, ThingEvent, thing_ids)
    rows = await _by_thing(db, workspace_id, ThingPurchase, thing_ids)
    return [FollowLine(lag, _reason(lag, events[lag.thing.id], rows[lag.thing.id])) for lag in lags]


async def _by_thing(
    db: AsyncSession, workspace_id: UUID, model, thing_ids: Iterable[UUID]
) -> dict[UUID, list]:
    held: dict[UUID, list] = defaultdict(list)
    for batch in batches(sorted(thing_ids)):
        for row in (
            await db.execute(
                select(model)
                .where(model.workspace_id == workspace_id, model.thing_id.in_(batch))
                .order_by(model.id)
                .execution_options(populate_existing=True)
            )
        ).scalars():
            held[row.thing_id].append(row)
    return held
