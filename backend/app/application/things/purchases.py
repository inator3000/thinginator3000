"""A Thing's purchases: each time it was bought, how many and what they cost.

A purchase stores what all of it cost together (``total``); the price of one
is ``total / quantity`` to the cent. The Thing's own purchase columns read as
the purchase it shows (``shown``, one at most), its ``price`` being the price
of one, as before. Both are kept in step in the same transaction:

- the purchase commands below (add, change, delete) show the latest purchase
  (the latest day; one with no day after all dated ones; the newest recorded
  on a tie) and set the Thing's columns from it (``_elect``);
- a split divides the purchases with the pieces (``share``): what was paid is
  the sum of the purchases (``value``), so none may be counted twice;
- every other path that writes the Thing's columns (its form, a bulk edit and
  its undo, an import, a duplicate) calls ``follow_thing``: the shown
  purchase takes the columns' values, and stays the shown one whatever its
  day becomes, so the next save writes the same purchase. With none shown, a
  value written makes one; every value cleared removes the shown one (the
  others stay, and the Thing shows none until the next purchase). What it
  removes it answers (``kept``), so a bulk edit's undo puts the same rows
  back (``follow_things(..., put_back=...)``).

Recording a purchase may add its quantity to the Thing's (``add_to_stock``):
by default every purchase but the first, which the Thing's quantity counts
already. One History entry says so (``purchase_added``, with the quantity's
change), never carried on by a run of − and + presses. Changing or deleting a
purchase never changes the Thing's quantity: that is the stock, set apart.

A class field may follow a purchase column or the quantity, so the commands
take the workspace's tree lock, then the Thing's row, as every other change
of a class value does, and hand on what they changed (``_hand_on``).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.classes import follow
from app.application.errors import (
    purchase_limit,
    purchase_not_found,
    purchase_receipt_not_found,
    purchase_stock_full,
)
from app.application.settings.commands import default_currency
from app.application.things import auto_names, tree
from app.application.things.history import event
from app.application.things.queries import get_owned_thing
from app.contracts.purchases import (
    PURCHASE_MAX,
    PurchaseCheapestOut,
    PurchaseDeletedOut,
    PurchaseIn,
    PurchaseListOut,
    PurchaseOut,
    PurchasePatch,
    PurchaseSavedOut,
    PurchaseStatsOut,
)
from app.contracts.things import QUANTITY_MAX
from app.ports.persistence import UnitOfWorkFactory
from db.models import Thing, ThingFile, ThingPurchase, utc_now

CENT = Decimal("0.01")
# The Thing's columns a purchase gives it; ``price`` is one of it.
COLUMNS = ("purchased_at", "price", "currency", "vendor", "link")
# Those that record a purchase: a currency alone does not.
RECORDED = ("purchased_at", "price", "vendor", "link")


def unit_price(total: Decimal | None, quantity: int) -> Decimal | None:
    if total is None:
        return None
    return (Decimal(total) / max(quantity, 1)).quantize(CENT, rounding=ROUND_HALF_UP)


def stamp(at: datetime) -> datetime:
    return at if at.tzinfo is not None else at.replace(tzinfo=UTC)


def latest_first(rows: list[ThingPurchase]) -> list[ThingPurchase]:
    return sorted(
        rows,
        key=lambda row: (
            row.purchased_at is not None,
            row.purchased_at or date.min,
            stamp(row.created_at),
            row.id,
        ),
        reverse=True,
    )


async def _rows(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> list[ThingPurchase]:
    found = (
        await db.execute(
            select(ThingPurchase).where(
                ThingPurchase.workspace_id == workspace_id, ThingPurchase.thing_id == thing_id
            )
        )
    ).scalars()
    return latest_first(list(found))


def show(thing: Thing, row: ThingPurchase | None) -> None:
    """The Thing's purchase columns as ``row``; none: all cleared."""

    if row is None:
        for column in COLUMNS:
            setattr(thing, column, None)
        return
    thing.purchased_at = row.purchased_at
    thing.vendor = row.vendor
    thing.link = row.link
    thing.price = unit_price(row.total, row.quantity)
    thing.currency = row.currency


async def _elect(db: AsyncSession, thing: Thing, rows: list[ThingPurchase]) -> None:
    """Show the latest of ``rows`` (the Thing's purchases now), none without any."""

    latest = latest_first(rows)[0] if rows else None
    for row in rows:
        if row.shown and row is not latest:
            row.shown = False
    # The one shown before is let go first: one shown at most, at every flush.
    await db.flush()
    if latest is not None:
        latest.shown = True
    show(thing, latest)


def _reads_as(thing: Thing, row: ThingPurchase) -> bool:
    """The Thing's own purchase columns are what ``row`` gives them."""

    own = (thing.purchased_at, thing.price, thing.vendor, thing.link)
    return own == (row.purchased_at, unit_price(row.total, row.quantity), row.vendor, row.link)


def _total(price: Decimal | None, quantity: int) -> Decimal | None:
    return None if price is None else Decimal(price) * quantity


async def follow_thing(
    db: AsyncSession, thing: Thing, rows: list[ThingPurchase] | None = None
) -> list[dict]:
    """The Thing's purchase columns were written another way: the purchase it
    shows takes them, and stays the one it shows. ``rows``: its purchases,
    when the caller read them already. Answers the purchases it removed, each
    as ``kept`` keeps it."""

    if rows is None:
        rows = await _rows(db, thing.workspace_id, thing.id)
    if not thing.purchase_shown:
        # Its Purchase block hidden: its values and its purchases are gone.
        removed = [kept(row) for row in rows]
        for row in rows:
            await db.delete(row)
        return removed
    shown = next((row for row in rows if row.shown), None)
    recorded = any(getattr(thing, column) is not None for column in RECORDED)
    if shown is None:
        if recorded:
            # The first purchase bought the Thing's quantity; one more, one.
            quantity = 1 if rows else min(max(thing.quantity or 1, 1), QUANTITY_MAX)
            db.add(
                ThingPurchase(
                    workspace_id=thing.workspace_id,
                    thing_id=thing.id,
                    purchased_at=thing.purchased_at,
                    vendor=thing.vendor,
                    link=thing.link,
                    quantity=quantity,
                    total=_total(thing.price, quantity),
                    currency=thing.currency,
                    shown=True,
                )
            )
        return []
    if not recorded:
        # Every value cleared: the purchase they showed goes; the others stay.
        removed = [kept(shown)]
        await db.delete(shown)
        return removed
    shown.purchased_at = thing.purchased_at
    shown.vendor = thing.vendor
    shown.link = thing.link
    shown.currency = thing.currency
    if thing.price is None:
        shown.total = None
    elif unit_price(shown.total, shown.quantity) != thing.price:
        shown.total = _total(thing.price, shown.quantity)
    return []


def kept(row: ThingPurchase) -> dict:
    """A purchase as a bulk edit keeps it for its undo (JSON)."""

    return {
        "id": str(row.id),
        "purchased_at": None if row.purchased_at is None else row.purchased_at.isoformat(),
        "vendor": row.vendor,
        "link": row.link,
        "quantity": row.quantity,
        "total": None if row.total is None else str(Decimal(row.total).quantize(CENT)),
        "currency": row.currency,
        "shown": bool(row.shown),
        "receipt_file_id": None if row.receipt_file_id is None else str(row.receipt_file_id),
        "created_at": stamp(row.created_at).isoformat(),
        "created_by_id": None if row.created_by_id is None else str(row.created_by_id),
    }


async def _put_back(
    db: AsyncSession, thing: Thing, rows: list[ThingPurchase], removed: list[dict]
) -> None:
    """The purchases a bulk edit removed, back as they were (``rows``: the
    Thing's purchases now, which the ones put back join). A receipt deleted
    since stays cleared; one shown now keeps being the shown one."""

    held = {row.id for row in rows}
    receipts = await _receipts(db, thing.workspace_id, thing.id)
    showing = any(row.shown for row in rows)
    for entry in removed:
        purchase_id = UUID(entry["id"])
        if purchase_id in held:
            continue
        receipt = None if entry["receipt_file_id"] is None else UUID(entry["receipt_file_id"])
        shown = bool(entry["shown"]) and not showing
        showing |= shown
        row = ThingPurchase(
            id=purchase_id,
            workspace_id=thing.workspace_id,
            thing_id=thing.id,
            purchased_at=None
            if entry["purchased_at"] is None
            else date.fromisoformat(entry["purchased_at"]),
            vendor=entry["vendor"],
            link=entry["link"],
            quantity=entry["quantity"],
            total=None if entry["total"] is None else Decimal(entry["total"]),
            currency=entry["currency"],
            shown=shown,
            receipt_file_id=receipt if receipt in receipts else None,
            created_at=datetime.fromisoformat(entry["created_at"]),
            created_by_id=None if entry["created_by_id"] is None else UUID(entry["created_by_id"]),
        )
        db.add(row)
        rows.append(row)
    await db.flush()


async def follow_things(
    db: AsyncSession,
    workspace_id: UUID,
    thing_ids: list[UUID],
    put_back: dict[UUID, list[dict]] | None = None,
) -> dict[UUID, list[dict]]:
    """``follow_thing`` for Things whose columns a set-based update wrote;
    ``put_back``: purchases an undone bulk edit removed, back first. Answers
    the purchases removed, per Thing."""

    removed: dict[UUID, list[dict]] = {}
    for start in range(0, len(thing_ids), 1000):
        chunk = thing_ids[start : start + 1000]
        things = (
            await db.execute(
                select(Thing)
                .where(Thing.workspace_id == workspace_id, Thing.id.in_(chunk))
                .execution_options(populate_existing=True)
            )
        ).scalars()
        held: dict[UUID, list[ThingPurchase]] = {}
        for row in (
            await db.execute(
                select(ThingPurchase).where(
                    ThingPurchase.workspace_id == workspace_id, ThingPurchase.thing_id.in_(chunk)
                )
            )
        ).scalars():
            held.setdefault(row.thing_id, []).append(row)
        for thing in list(things):
            rows = held.get(thing.id, [])
            if put_back and put_back.get(thing.id):
                await _put_back(db, thing, rows, put_back[thing.id])
            gone = await follow_thing(db, thing, rows)
            if gone:
                removed[thing.id] = gone
    return removed


async def marks(db: AsyncSession, workspace_id: UUID, thing_ids: list[UUID]) -> dict[UUID, str]:
    """Each Thing's purchases as one mark: a digest of every one, as ``kept``
    keeps it. A bulk edit keeps it, so its undo (which may remove purchases)
    refuses a Thing whose purchases changed since."""

    held: dict[UUID, list[dict]] = {thing_id: [] for thing_id in thing_ids}
    for start in range(0, len(thing_ids), 1000):
        chunk = thing_ids[start : start + 1000]
        for row in (
            await db.execute(
                select(ThingPurchase)
                .where(
                    ThingPurchase.workspace_id == workspace_id, ThingPurchase.thing_id.in_(chunk)
                )
                .execution_options(populate_existing=True)
            )
        ).scalars():
            held[row.thing_id].append(kept(row))
    return {thing_id: _mark(rows) for thing_id, rows in held.items()}


def _mark(rows: list[dict]) -> str:
    ordered = sorted(rows, key=lambda row: row["id"])
    return hashlib.sha256(json.dumps(ordered, sort_keys=True).encode()).hexdigest()


# The mark of a Thing with no purchase.
NONE_MARK = _mark([])


async def restore(db: AsyncSession, thing: Thing, rows: list, files: dict[str, UUID]) -> None:
    """An import's purchases of a new Thing (``OwnPurchase`` rows, in the
    order recorded), their receipts among its ``files``. The Thing's purchase
    columns, as the export has them, read as the one it says is shown; an
    older export does not say, so there it is the one they agree with, else
    the latest. With nothing in them none is shown, as it was there."""

    made = []
    shown = None
    for row in rows:
        purchase = ThingPurchase(
            workspace_id=thing.workspace_id,
            thing_id=thing.id,
            purchased_at=row.purchased_at,
            vendor=row.vendor,
            link=row.link,
            quantity=row.quantity,
            total=row.total,
            currency=row.currency,
            receipt_file_id=files.get(row.receipt) if row.receipt else None,
        )
        if row.created_at is not None:
            purchase.created_at = row.created_at
        db.add(purchase)
        made.append(purchase)
        if row.shown and shown is None:
            shown = purchase
    await db.flush()
    if shown is None:
        if all(getattr(thing, column) is None for column in RECORDED):
            return
        alike = [purchase for purchase in latest_first(made) if _reads_as(thing, purchase)]
        if not alike:
            await _elect(db, thing, made)
            return
        shown = alike[0]
    shown.shown = True
    show(thing, shown)


async def drop_all(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> int:
    """Delete every purchase of the Thing (its Purchase block hidden); how many."""

    count = await db.scalar(
        select(func.count())
        .select_from(ThingPurchase)
        .where(ThingPurchase.workspace_id == workspace_id, ThingPurchase.thing_id == thing_id)
    )
    await db.execute(
        delete(ThingPurchase).where(
            ThingPurchase.workspace_id == workspace_id, ThingPurchase.thing_id == thing_id
        ),
        execution_options={"synchronize_session": False},
    )
    return count or 0


async def _receipts(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> dict[UUID, str]:
    rows = await db.execute(
        select(ThingFile.id, ThingFile.name).where(
            ThingFile.workspace_id == workspace_id,
            ThingFile.thing_id == thing_id,
            ThingFile.role == "document",
        )
    )
    return {file_id: name for file_id, name in rows}


async def _check_receipt(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, file_id: UUID | None
) -> None:
    if file_id is not None and file_id not in await _receipts(db, workspace_id, thing_id):
        raise purchase_receipt_not_found()


def purchase_out(row: ThingPurchase, receipts: dict[UUID, str]) -> PurchaseOut:
    return PurchaseOut(
        id=row.id,
        purchased_at=row.purchased_at,
        vendor=row.vendor,
        link=row.link,
        quantity=row.quantity,
        total=row.total,
        unit_price=unit_price(row.total, row.quantity),
        currency=row.currency,
        receipt_file_id=row.receipt_file_id,
        receipt_name=receipts.get(row.receipt_file_id) if row.receipt_file_id else None,
        created_at=row.created_at,
    )


def stats(rows: list[ThingPurchase]) -> list[PurchaseStatsOut]:
    """Per currency, the latest purchase's first: the average price of one
    (all of them together over how many) and the cheapest one. Prices in two
    currencies are never averaged together."""

    by_currency: dict[str, list[ThingPurchase]] = {}
    for row in rows:
        if row.total is not None and row.currency is not None:
            by_currency.setdefault(row.currency, []).append(row)
    lines = []
    for currency, priced in by_currency.items():
        total = sum((Decimal(row.total) for row in priced), Decimal(0))
        bought = sum(row.quantity for row in priced)
        # The cheapest one; the latest of those that cost as little.
        cheapest = min(priced, key=lambda row: unit_price(row.total, row.quantity))
        lines.append(
            PurchaseStatsOut(
                currency=currency,
                purchases=len(priced),
                average_unit_price=unit_price(total, bought),
                cheapest=PurchaseCheapestOut(
                    purchase_id=cheapest.id,
                    vendor=cheapest.vendor,
                    unit_price=unit_price(cheapest.total, cheapest.quantity),
                ),
            )
        )
    return lines


async def _listed(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> PurchaseListOut:
    rows = await _rows(db, workspace_id, thing_id)
    receipts = await _receipts(db, workspace_id, thing_id)
    return PurchaseListOut(items=[purchase_out(row, receipts) for row in rows], stats=stats(rows))


async def list_purchases(
    thing_id: UUID, workspace: OperationContext, db: AsyncSession
) -> PurchaseListOut:
    thing = await get_owned_thing(db, workspace.workspace_id, thing_id)
    return await _listed(db, workspace.workspace_id, thing.id)


def ref(row: ThingPurchase) -> dict:
    """How the history names a purchase."""

    return {
        "id": row.id,
        "purchased_at": row.purchased_at,
        "vendor": row.vendor,
        "quantity": row.quantity,
        "total": row.total,
        "currency": row.currency,
    }


async def _currency(
    db: AsyncSession, thing: Thing, total: Decimal | None, currency: str | None
) -> str | None:
    """A priced purchase keeps its currency: the Thing's, else the workspace's."""

    if total is None or currency is not None:
        return currency
    return thing.currency or await default_currency(db, thing.workspace_id)


async def _owned(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, purchase_id: UUID
) -> ThingPurchase:
    row = await db.scalar(
        select(ThingPurchase).where(
            ThingPurchase.id == purchase_id,
            ThingPurchase.workspace_id == workspace_id,
            ThingPurchase.thing_id == thing_id,
        )
    )
    if row is None:
        raise purchase_not_found()
    return row


def pieces_from(
    held: list[tuple[ThingPurchase, int]], shown: ThingPurchase | None, count: int
) -> dict[UUID, int]:
    """How many of ``count`` pieces split off a Thing are of each of its
    purchases (``held``, the latest first, with how many each says): of the
    one it shows, which keeps one, then of the latest of the others. Those no
    purchase says are left out."""

    pieces: dict[UUID, int] = {}
    left = count
    for row, quantity in sorted(held, key=lambda one: one[0] is not shown):
        taken = min(left, quantity - 1 if row is shown else quantity)
        if taken > 0:
            pieces[row.id] = taken
            left -= taken
    return pieces


async def share(db: AsyncSession, source: Thing, moved: Thing, count: int) -> None:
    """``count`` pieces of ``source`` are ``moved`` now, a Thing split off it
    with the same columns: their purchases go with them, and both together
    were paid for what ``source`` was.

    They are taken from the purchase ``source`` shows, then from the latest of
    the others; it keeps one piece of the one it shows, so both keep their
    price (to a cent, where a total does not divide evenly). Pieces no purchase says (counted up by hand) were at that price:
    ``moved`` records them so. The caller holds the tree lock and takes the
    pieces off ``source.quantity`` first."""

    before = {**_sources(source), "quantity": source.quantity + count}
    rows = await _rows(db, source.workspace_id, source.id)
    if not rows:
        await follow_thing(db, moved, [])
        await _hand_on(db, moved, before)
        await _hand_on(db, source, before)
        return
    shown = next((row for row in rows if row.shown), None)
    said = pieces_from([(row, row.quantity) for row in rows], shown, count)
    taken: list[ThingPurchase] = []
    of_shown: ThingPurchase | None = None
    for row in sorted(rows, key=lambda row: not row.shown):
        pieces = said.get(row.id, 0)
        unsaid = 0
        if row is shown:
            # More pieces than the purchases say and the one it keeps.
            unsaid = max(0, count - (sum(one.quantity for one in rows) - 1))
        if not pieces and not unsaid:
            continue
        total = None
        if row.total is not None:
            total = (Decimal(row.total) * pieces / row.quantity).quantize(
                CENT, rounding=ROUND_HALF_UP
            )
            row.total = Decimal(row.total) - total
            total += Decimal(source.price or 0) * unsaid
        taken.append(
            ThingPurchase(
                workspace_id=moved.workspace_id,
                thing_id=moved.id,
                purchased_at=row.purchased_at,
                vendor=row.vendor,
                link=row.link,
                quantity=pieces + unsaid,
                total=total,
                currency=row.currency,
                created_at=row.created_at,
            )
        )
        if row is shown:
            of_shown = taken[-1]
        if pieces == row.quantity:
            await db.delete(row)
        else:
            row.quantity -= pieces
    db.add_all(taken)
    await db.flush()
    if shown is not None:
        show(source, shown)
        # The one it shows is the source's too, where it has pieces of it.
        await _elect(db, moved, [of_shown] if of_shown is not None else taken)
    await _hand_on(db, moved, before)
    await _hand_on(db, source, before)


def _sources(thing: Thing) -> dict:
    """What a purchase may change on its Thing, as class fields follow it."""

    return {column: getattr(thing, column) for column in (*COLUMNS, "quantity")}


async def _reveal(db: AsyncSession, thing: Thing) -> None:
    """A purchase written on a Thing whose Purchase block is hidden shows it
    again, as any value written into it does (``builtin.reveal``): hidden,
    the next change of its columns would drop its purchases (``follow_thing``)."""

    from app.application.things import builtin

    db.add_all(await builtin.reveal(db, thing.workspace_id, thing, builtin.PURCHASE))


async def _hand_on(db: AsyncSession, thing: Thing, before: dict) -> None:
    """The fields that follow a column a purchase command changed (``before``:
    ``_sources`` before it) take its value, as on a save of the Thing's form
    (``follow.propagate``), and a name its template makes of them follows.
    The Thing is changed now, by a purchase it does not show too."""

    changed = [column for column, value in _sources(thing).items() if value != before[column]]
    changes = await follow.propagate(db, thing.workspace_id, thing, columns=changed)
    if changes:
        db.add(event(thing.workspace_id, thing.id, "fields_changed", {"changes": changes}))
    thing.updated_at = utc_now()
    if changed:
        await auto_names.refresh(db, thing.workspace_id, [thing.id])


async def add_purchase(
    thing_id: UUID,
    payload: PurchaseIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> PurchaseSavedOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        # The Thing's row lock: two purchases at once add up, one after the other.
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        sources = _sources(thing)
        rows = await _rows(db, workspace_id, thing.id)
        if len(rows) >= PURCHASE_MAX:
            raise purchase_limit(PURCHASE_MAX)
        await _check_receipt(db, workspace_id, thing.id, payload.receipt_file_id)
        total = payload.total
        if total is None:
            total = _total(payload.unit_price, payload.quantity)
        total = None if total is None else Decimal(total).quantize(CENT)
        stocked = payload.add_to_stock if payload.add_to_stock is not None else bool(rows)
        before = thing.quantity
        if stocked:
            if before + payload.quantity > QUANTITY_MAX:
                raise purchase_stock_full(before, QUANTITY_MAX)
            thing.quantity = before + payload.quantity
        row = ThingPurchase(
            workspace_id=workspace_id,
            thing_id=thing.id,
            purchased_at=payload.purchased_at,
            vendor=payload.vendor,
            link=payload.link,
            quantity=payload.quantity,
            total=total,
            currency=await _currency(db, thing, total, payload.currency),
            receipt_file_id=payload.receipt_file_id,
        )
        db.add(row)
        await db.flush()
        await _elect(db, thing, [row, *rows])
        recorded: dict = {"purchase": ref(row)}
        if stocked:
            recorded["quantity"] = {"from": before, "to": thing.quantity}
        db.add(event(workspace_id, thing.id, "purchase_added", recorded))
        await _reveal(db, thing)
        await _hand_on(db, thing, sources)
        result = PurchaseSavedOut(
            purchase=purchase_out(row, await _receipts(db, workspace_id, thing.id)),
            thing_quantity=thing.quantity,
        )
        await uow.commit()
        return result


async def update_purchase(
    thing_id: UUID,
    purchase_id: UUID,
    payload: PurchasePatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> PurchaseSavedOut:
    workspace_id = workspace.workspace_id
    sent = payload.model_fields_set
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        sources = _sources(thing)
        row = await _owned(db, workspace_id, thing.id, purchase_id)
        if "receipt_file_id" in sent:
            await _check_receipt(db, workspace_id, thing.id, payload.receipt_file_id)
        before, receipt_was = ref(row), row.receipt_file_id
        for field in ("purchased_at", "vendor", "link", "receipt_file_id"):
            if field in sent:
                setattr(row, field, getattr(payload, field))
        quantity_was = row.quantity
        if payload.quantity is not None:
            row.quantity = payload.quantity
        if "total" in sent:
            row.total = None if payload.total is None else Decimal(payload.total).quantize(CENT)
        elif "unit_price" in sent:
            row.total = _total(payload.unit_price, row.quantity)
        elif row.quantity != quantity_was and row.total is not None:
            # The price of one stays: how many changed, not what one cost.
            row.total = _total(unit_price(row.total, quantity_was), row.quantity)
        if "currency" in sent:
            row.currency = payload.currency
        row.currency = await _currency(db, thing, row.total, row.currency)
        await _elect(db, thing, await _rows(db, workspace_id, thing.id))
        after = ref(row)
        changes = {
            key: {"from": before[key], "to": after[key]}
            for key in after
            if key != "id" and before[key] != after[key]
        }
        if changes:
            db.add(
                event(
                    workspace_id,
                    thing.id,
                    "purchase_updated",
                    {"purchase": after, "changes": changes},
                )
            )
        await _reveal(db, thing)
        if changes or row.receipt_file_id != receipt_was:
            await _hand_on(db, thing, sources)
        result = PurchaseSavedOut(
            purchase=purchase_out(row, await _receipts(db, workspace_id, thing.id)),
            thing_quantity=thing.quantity,
        )
        await uow.commit()
        return result


async def remove_purchase(
    thing_id: UUID,
    purchase_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> PurchaseDeletedOut:
    """Deletes one purchase; the Thing's quantity stays as it is."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        sources = _sources(thing)
        row = await _owned(db, workspace_id, thing.id, purchase_id)
        db.add(event(workspace_id, thing.id, "purchase_removed", {"purchase": ref(row)}))
        await db.delete(row)
        await db.flush()
        await _elect(db, thing, await _rows(db, workspace_id, thing.id))
        await _hand_on(db, thing, sources)
        await uow.commit()
        return PurchaseDeletedOut(id=purchase_id)
