"""Splits made before a split divided the purchases: what to take out.

Such a split gave the moved part a purchase of its own and left the whole one
on the source, so what both cost says the pieces twice. ``plan`` reads the
``split_into`` entries of a workspace's History and works out, for each source,
what a split would have taken from its purchases (``purchases.pieces_from``),
at the price the part was recorded with: together they then cost what was paid.

**Which splits are old.** A split that divides copies the purchase to the part
with the time it was recorded, which is before the part was made; one that did
not recorded a new purchase, after it. Where the part no longer shows that, a
split earlier than one known to be old is old, one later than one known to
divide is not: the update came once. A purchase says when its row was written
in its id (``row_ids``), so one recorded after a split (or moved into its table
by the migration, from the pieces that were left) is not one the split took from.

**What is certain.** The part still has the purchase it was recorded with, and
nothing but what History says happened to the source's since: no purchase of
its own changed or removed, none changed with no entry. Else the source is
listed with the reason and never written. A repair leaves a
``purchase_updated`` entry naming the splits it settled (``splits``), so they
are not settled twice.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.batches import batches
from app.application.row_ids import made_at
from app.application.things.purchases import (
    CENT,
    latest_first,
    pieces_from,
    stamp,
    unit_price,
)
from db.models import Thing, ThingEvent, ThingPurchase

REASON = "split_repair"
# Rows one request writes are this close to each other.
TOGETHER = timedelta(seconds=5)

REASONS = {
    "imported": "it came with an import, which made its purchases anew",
    "entry_deleted": "a split it was the source of is no longer in its History",
    "part_deleted": "a part split off it was deleted, so its cost is counted once now",
    "part_purchase_gone": "a part split off it no longer has the purchase it was recorded with,"
    " so nothing says whether the pieces are counted twice",
    "part_purchase_changed": "the purchase of a part split off it was changed since",
    "purchase_changed": "a purchase of it was changed by hand after a split",
    "purchase_removed": "a purchase of it was removed after a split",
    "no_entry": "a purchase of it was changed after a split and no History entry says how",
    "which_purchase": "it was bought more than once and the pieces may be of several purchases",
    "price": "its price and the part's do not agree",
    "rounding": "the price of one is too small to divide what was paid",
}


@dataclass
class Row:
    """A purchase as it is, and as the repair leaves it."""

    id: UUID
    quantity: int
    total: Decimal | None
    currency: str | None
    new_quantity: int
    new_total: Decimal | None


@dataclass
class Part:
    """A split of the Thing: what went, and whether the part is still there."""

    split_id: UUID
    thing_id: UUID | None
    name: str
    asset_id: int | None
    count: int
    at: datetime
    # What the purchase the split recorded for it says now, if it has it.
    total: Decimal | None
    currency: str | None


@dataclass
class SplitLine:
    """One source: certain (``reason`` None) with its purchases before and
    after, or a reason why it needs a look."""

    thing: Thing
    parts: list[Part]
    rows: list[Row] = field(default_factory=list)
    reason: str | None = None


@dataclass
class SplitPlan:
    lines: list[SplitLine] = field(default_factory=list)
    # Sources with nothing to do: divided by the split, settled by an earlier
    # repair, corrected by hand to the same count.
    right: int = 0
    by_hand: int = 0


class _Look(Exception):
    """The history does not prove what a source's purchases should be."""


class _ByHand(Exception):
    """Its owner took the pieces out already."""


def _uuid(value: object) -> UUID | None:
    try:
        return UUID(str(value))
    except ValueError:
        return None


def _written(row_id: UUID, created_at: datetime) -> datetime:
    return made_at(row_id) or stamp(created_at)


@dataclass
class _Known:
    """What was read of the workspace."""

    things: dict[UUID, Thing]
    rows: dict[UUID, list[ThingPurchase]]
    events: dict[UUID, list[ThingEvent]]

    def splits(self, thing_id: UUID) -> list[ThingEvent]:
        return [e for e in self.events.get(thing_id, ()) if e.event_type == "split_into"]


def _part_id(split: ThingEvent) -> UUID | None:
    return _uuid(((split.payload or {}).get("thing") or {}).get("id"))


def _count(split: ThingEvent) -> int:
    return int((split.payload or {}).get("count") or 0)


def _replayed(known: _Known, thing_id: UUID, split: ThingEvent) -> bool:
    """Written by the import that brought the Thing: a split of another install."""

    return any(
        entry.event_type == "imported" and entry.id.int > split.id.int
        for entry in known.events.get(thing_id, ())
    )


def _own_purchase(known: _Known, split: ThingEvent) -> ThingPurchase | None:
    """The purchase an old split recorded for the part: written with the split,
    dated by itself."""

    part = known.things.get(_part_id(split))
    if part is None:
        return None
    for row in known.rows.get(part.id, ()):
        if (
            stamp(row.created_at) >= stamp(part.created_at)
            and abs(_written(row.id, row.created_at) - _written(split.id, split.created_at))
            <= TOGETHER
        ):
            return row
    return None


def _divided(known: _Known, split: ThingEvent) -> bool:
    """The part has a purchase recorded before the part was made: the source's."""

    part = known.things.get(_part_id(split))
    return part is not None and any(
        stamp(row.created_at) < stamp(part.created_at) for row in known.rows.get(part.id, ())
    )


def _before(known: _Known, thing_id: UUID, split: ThingEvent) -> list[ThingPurchase]:
    """The Thing's purchases that were there when it was split."""

    return [row for row in known.rows.get(thing_id, ()) if row.id.int < split.id.int]


@dataclass(frozen=True)
class Update:
    """When this install's splits began to divide, as far as its data says:
    after ``old``, not after ``new``."""

    old: int | None = None
    new: int | None = None

    def is_old(self, known: _Known, split: ThingEvent) -> bool | None:
        """None: nothing says."""

        if _divided(known, split):
            return False
        if _own_purchase(known, split) is not None:
            return True
        if self.old is not None and self.new is not None and self.old >= self.new:
            # An older version ran again (a backup put back): no one moment.
            return None
        at = split.id.int
        if self.old is not None and at <= self.old:
            return True
        if self.new is not None and at >= self.new:
            return False
        return None


def _update(known: _Known) -> Update:
    old: list[int] = []
    new: list[int] = []
    for thing_id in known.things:
        for split in known.splits(thing_id):
            if _replayed(known, thing_id, split):
                continue
            if _divided(known, split):
                new.append(split.id.int)
            elif _before(known, thing_id, split) and _own_purchase(known, split) is not None:
                old.append(split.id.int)
    return Update(max(old, default=None), min(new, default=None))


def _settled(events: Iterable[ThingEvent]) -> set[str]:
    return {
        split_id
        for entry in events
        if (entry.payload or {}).get("reason") == REASON
        for split_id in entry.payload.get("splits", ())
    }


def _pieces_taken(events: Iterable[ThingEvent], row_id: UUID) -> int:
    """How many a repair took from the purchase."""

    return sum(
        int(change["from"]) - int(change["to"])
        for entry in events
        if (entry.payload or {}).get("reason") == REASON
        and _uuid((entry.payload.get("purchase") or {}).get("id")) == row_id
        and (change := (entry.payload.get("changes") or {}).get("quantity"))
    )


def _check_part(known: _Known, update: Update, split: ThingEvent, price: Decimal | None) -> None:
    """The part still has the purchase the split recorded, at ``price`` each."""

    part = known.things.get(_part_id(split))
    if part is None:
        raise _Look("part_deleted")
    row = _own_purchase(known, split)
    if row is None:
        raise _Look("part_purchase_gone")
    events = known.events.get(part.id, [])
    # Pieces that went on since, with what they cost: split off the part by a
    # split that divides, or taken out by a repair of it.
    gone = _pieces_taken(events, row.id) + sum(
        _count(later) for later in known.splits(part.id) if update.is_old(known, later) is False
    )
    if row.quantity + gone != _count(split):
        raise _Look("part_purchase_changed")
    if unit_price(row.total, row.quantity) != price:
        edited = any("price" in _changes(entry) for entry in events) or any(
            entry.event_type == "purchase_updated" for entry in events
        )
        raise _Look("part_purchase_changed" if edited else "price")


def _changes(entry: ThingEvent) -> dict:
    """The Thing's own fields an entry says were changed."""

    if entry.event_type != "updated":
        return {}
    return (entry.payload or {}).get("changes") or {}


def _by_hand(since: list[ThingEvent], there: set[UUID]) -> int:
    """Pieces its owner took out of the purchases since the first split; a
    look where what was changed is not just that."""

    taken = 0
    for entry in since:
        payload = entry.payload or {}
        if payload.get("reason") == REASON:
            continue
        row_id = _uuid((payload.get("purchase") or {}).get("id"))
        if entry.event_type == "purchase_removed" and row_id in there | {None}:
            raise _Look("purchase_removed")
        if entry.event_type == "purchase_updated" and row_id in there | {None}:
            changes = payload.get("changes") or {}
            if "quantity" in changes:
                taken += int(changes["quantity"]["from"]) - int(changes["quantity"]["to"])
                if taken <= 0:
                    raise _Look("purchase_changed")
            elif {"total", "currency"} & set(changes):
                raise _Look("purchase_changed")
        # Emptied, the purchase it showed went; the block hidden, all did.
        cleared = (_changes(entry).get("price") or {"to": ""})["to"] is None
        hidden = entry.event_type == "builtin_removed" and payload.get("block") == "purchase"
        if cleared or hidden:
            raise _Look("purchase_removed")
    return taken


def _explained(row: ThingPurchase, first: datetime, events: list[ThingEvent]) -> bool:
    """The purchase's last change was before the first split, or is in History."""

    at = stamp(row.updated_at)
    return at <= first or any(
        abs(at - stamp(entry.created_at)) <= TOGETHER
        and (
            entry.event_type in ("purchase_added", "purchase_updated", "purchase_removed")
            or entry.event_type == "split_into"
            or bool(_changes(entry))
        )
        for entry in events
    )


def _shown_then(rows: list[ThingPurchase]) -> ThingPurchase:
    return next((row for row in rows if row.shown), None) or latest_first(rows)[0]


def _source(known: _Known, update: Update, thing: Thing, splits: list[ThingEvent]) -> list[Row]:
    """The source's purchases as they should be, for its old ``splits``."""

    events = known.events[thing.id]
    first = splits[0]
    since = [entry for entry in events if entry.id.int > first.id.int]
    there = {row.id for row in _before(known, thing.id, splits[-1])}
    # A purchase since removed was there too: its id says when it was recorded.
    there |= {
        row_id
        for entry in since
        if (row_id := _uuid(((entry.payload or {}).get("purchase") or {}).get("id")))
        and row_id.int < splits[-1].id.int
    }
    taken = _by_hand(since, there)
    if taken:
        if taken == sum(_count(split) for split in splits):
            raise _ByHand
        raise _Look("purchase_changed")

    now = {row.id: row for row in _as_they_are(known, thing)}
    later = any(row.id.int > first.id.int for row in known.rows[thing.id]) or any(
        entry.event_type == "purchase_added" for entry in since
    )
    divided_since = any(update.is_old(known, split) is False for split in known.splits(thing.id))
    for split in splits:
        rows = latest_first(_before(known, thing.id, split))
        shown = _shown_then(rows)
        price = unit_price(shown.total, shown.quantity)
        edits = [
            _changes(entry)["price"]["from"]
            for entry in since
            if entry.id.int > split.id.int and "price" in _changes(entry)
        ]
        if edits and later:
            raise _Look("which_purchase")
        # What one was then: before its price was edited, if it was.
        then = price
        if edits:
            then = None if edits[0] is None else Decimal(str(edits[0])).quantize(CENT)
        _check_part(known, update, split, then)
        own = _own_purchase(known, split)
        if own.currency != shown.currency:
            raise _Look("price")
        if len(rows) > 1 and (
            divided_since
            or (not edits and (own.purchased_at, own.vendor) != (shown.purchased_at, shown.vendor))
        ):
            raise _Look("which_purchase")
        left = [(row, now[row.id].new_quantity) for row in rows]
        pieces = pieces_from(left, shown, _count(split))
        if divided_since and sum(pieces.values()) != _count(split):
            raise _Look("which_purchase")
        for row, count in left:
            taking = pieces.get(row.id, 0)
            if not taking:
                continue
            if not _explained(row, stamp(first.created_at) + TOGETHER, events):
                raise _Look("no_entry")
            if unit_price(row.total, row.quantity) != price or row.currency != shown.currency:
                raise _Look("which_purchase")
            after = now[row.id]
            after.new_quantity = count - taking
            if price is None:
                continue
            after.new_total -= price * taking
            if after.new_total < 0 or (
                abs(unit_price(after.new_total, after.new_quantity) - price) > CENT
            ):
                raise _Look("rounding")
    return list(now.values())


def _as_they_are(known: _Known, thing: Thing) -> list[Row]:
    return [
        Row(row.id, row.quantity, row.total, row.currency, row.quantity, row.total)
        for row in latest_first(known.rows[thing.id])
    ]


def _line(known: _Known, update: Update, thing: Thing) -> SplitLine | None:
    """The Thing's line, None where there is nothing to say of its splits."""

    settled = _settled(known.events[thing.id])
    splits = [
        split
        for split in known.splits(thing.id)
        if str(split.id) not in settled
        and _count(split) > 0
        and _before(known, thing.id, split)
        and update.is_old(known, split) is not False
    ]
    replayed = [
        split
        for split in known.splits(thing.id)
        if _replayed(known, thing.id, split) and not _divided(known, split)
    ]
    if replayed and known.rows.get(thing.id):
        parts = [_part(known, split) for split in replayed]
        return SplitLine(thing, parts, _as_they_are(known, thing), "imported")
    if not splits:
        return None
    line = SplitLine(thing, [_part(known, split) for split in splits])
    line.rows = _as_they_are(known, thing)
    try:
        for split in splits:
            if _part_id(split) not in known.things:
                raise _Look("part_deleted")
            if update.is_old(known, split) is None:
                raise _Look("part_purchase_gone")
        line.rows = _source(known, update, thing, splits)
    except _Look as look:
        line.reason = str(look)
        return line
    if all(row.quantity == row.new_quantity for row in line.rows):
        # Pieces no purchase of it says (counted up by hand): none to take.
        return None
    return line


def _part(known: _Known, split: ThingEvent) -> Part:
    payload = split.payload or {}
    part_id = _part_id(split)
    thing = known.things.get(part_id)
    own = _own_purchase(known, split)
    return Part(
        split_id=split.id,
        thing_id=part_id if thing is not None else None,
        name=thing.name if thing is not None else str((payload.get("thing") or {}).get("name")),
        asset_id=payload.get("asset_id"),
        count=_count(split),
        at=stamp(split.created_at),
        total=own.total if own is not None else None,
        currency=own.currency if own is not None else None,
    )


async def _read(db: AsyncSession, workspace_id: UUID) -> tuple[_Known, set[UUID]]:
    """The Things that were split or split off, their purchases and History;
    and the sources a part names in whose own History no split of it is."""

    named: set[UUID] = set()
    pairs: set[tuple[UUID, UUID]] = set()
    claimed: set[tuple[UUID, UUID]] = set()
    for thing_id, kind, payload in await db.execute(
        select(ThingEvent.thing_id, ThingEvent.event_type, ThingEvent.payload).where(
            ThingEvent.workspace_id == workspace_id,
            ThingEvent.event_type.in_(("split_into", "split_from")),
        )
    ):
        other = _uuid(((payload or {}).get("thing") or {}).get("id"))
        named |= {thing_id} | ({other} if other else set())
        if other is not None:
            if kind == "split_into":
                pairs.add((thing_id, other))
            else:
                claimed.add((other, thing_id))
    things: dict[UUID, Thing] = {}
    rows: dict[UUID, list[ThingPurchase]] = defaultdict(list)
    events: dict[UUID, list[ThingEvent]] = defaultdict(list)
    fresh = {"populate_existing": True}
    for batch in batches(sorted(named)):
        for model, held in ((Thing, None), (ThingPurchase, rows), (ThingEvent, events)):
            key = Thing.id if model is Thing else model.thing_id
            found = await db.execute(
                select(model)
                .where(model.workspace_id == workspace_id, key.in_(batch))
                .order_by(model.id)
                .execution_options(**fresh)
            )
            for row in found.scalars():
                if held is None:
                    things[row.id] = row
                else:
                    held[row.thing_id].append(row)
    lost = {
        source
        for source, part in claimed - pairs
        if source in things
        and part in things
        # Not one that divided, nor one from before its purchases.
        and not any(stamp(row.created_at) < stamp(things[part].created_at) for row in rows[part])
        and any(row.id.int < part.int for row in rows[source])
    }
    return _Known(things, rows, events), lost


async def plan(db: AsyncSession, workspace_ids: list[UUID]) -> dict[UUID, SplitPlan]:
    """Each workspace's plan. All of them are read together: they were updated
    together, so one's splits tell when for the others."""

    read = {workspace_id: await _read(db, workspace_id) for workspace_id in workspace_ids}
    updates = [_update(known) for known, _lost in read.values()]
    update = Update(
        max((one.old for one in updates if one.old is not None), default=None),
        min((one.new for one in updates if one.new is not None), default=None),
    )
    plans = {}
    for workspace_id, (known, lost) in read.items():
        found = plans[workspace_id] = SplitPlan()
        for thing in known.things.values():
            if thing.id in lost and known.rows.get(thing.id):
                rows = _as_they_are(known, thing)
                found.lines.append(SplitLine(thing, [], rows, "entry_deleted"))
                continue
            if not known.splits(thing.id):
                continue
            try:
                line = _line(known, update, thing)
            except _ByHand:
                found.by_hand += 1
                continue
            if line is None:
                found.right += 1
            else:
                found.lines.append(line)
    return plans
