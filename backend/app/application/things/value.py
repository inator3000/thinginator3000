"""What Things cost: one rule for the dashboard's "What it cost" and its
spending charts, the value of what a Thing holds, ``sum(price)`` and the CSV.

A Thing cost what was paid for it: the sum of its recorded purchases, each in
its own currency and on its own day (three batteries for ₴1,260 in May, two
more for ₴900 in June: ₴2,160, ₴1,260 of it May's). How many of it there are
now is the stock, set apart: using some up takes nothing from what was paid.
A Thing with a price and no purchase that says one counts its price times its
quantity, on its own day. Currencies are never converted: every total is per
currency. ``things`` in a line counts Things, not pieces; one bought in two
currencies is in both lines.

A statement over ``Thing`` reads it through ``with_purchases``: a row per
purchase that says what it cost, one row for a Thing with none (so Things are
counted ``counted()``). ``latest_value`` is another question: the pieces
there are now at the price of the latest purchase.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, case, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.application.batches import batches
from app.contracts.things import ThingStatus
from db.models import Thing, ThingPurchase

CENT = Decimal("0.01")

# Where a Thing sits relative to the Thing whose value is asked for.
_SELF, _PART, _INSIDE = 0, 1, 2


def owned():
    return Thing.status == ThingStatus.OWNED.value


def priced():
    return Thing.price.is_not(None) & Thing.currency.is_not(None)


def with_purchases(statement: Select) -> Select:
    """``statement`` over ``Thing``, each joined to its purchases that say what
    they cost: what ``cost`` and the ones beside it read."""

    return statement.outerjoin(
        ThingPurchase,
        (ThingPurchase.workspace_id == Thing.workspace_id)
        & (ThingPurchase.thing_id == Thing.id)
        & ThingPurchase.total.is_not(None),
    )


def _paid_or(paid, without):
    return case((ThingPurchase.id.is_not(None), paid), else_=without)


def costed():
    """Something says what the Thing cost: a purchase, else its own price."""

    return ThingPurchase.id.is_not(None) | priced()


def cost():
    """What was paid: a purchase's total, or a Thing's price times its quantity."""

    return _paid_or(ThingPurchase.total, Thing.price * Thing.quantity)


def cost_currency():
    return _paid_or(ThingPurchase.currency, Thing.currency)


def cost_day():
    """The day it was paid, if one was recorded."""

    return _paid_or(ThingPurchase.purchased_at, Thing.purchased_at)


def counted():
    """How many Things, however many purchases each has."""

    return func.count(Thing.id.distinct())


def latest_value():
    """The pieces there are now at the price of the latest purchase: what a
    list's Price shows and ``sort:price`` compares, not what was paid."""

    return Thing.price * Thing.quantity


async def costs(
    db: AsyncSession, workspace_id: UUID, thing_ids: Iterable[UUID]
) -> dict[UUID, dict[str, Decimal]]:
    """What each of these Things cost, per currency."""

    paid: dict[UUID, dict[str, Decimal]] = {thing_id: {} for thing_id in thing_ids}
    currency = cost_currency()
    for batch in batches(paid):
        for thing_id, code, total in await db.execute(
            with_purchases(select(Thing.id, currency, func.sum(cost())).select_from(Thing))
            .where(Thing.workspace_id == workspace_id, Thing.id.in_(batch), costed())
            .group_by(Thing.id, currency)
            .order_by(Thing.id, currency)
        ):
            paid[thing_id][code] = Decimal(total).quantize(CENT)
    return paid


def currency_lines(
    totals: Iterable[tuple[str, Decimal | float | int, int]], first: str | None
) -> list[dict]:
    """``(currency, total, things)`` rows as response lines: ``first`` leads,
    then the currencies most Things are priced in."""

    lines = [
        {"currency": currency, "total": Decimal(total).quantize(CENT), "things": things}
        for currency, total, things in totals
    ]
    lines.sort(key=lambda line: (line["currency"] != first, -line["things"], line["currency"]))
    return lines


def _merge(*groups: dict[str, tuple[Decimal, int]]) -> dict[str, tuple[Decimal, int]]:
    merged: dict[str, tuple[Decimal, int]] = {}
    for group in groups:
        for currency, (total, things) in group.items():
            had_total, had_things = merged.get(currency, (Decimal(0), 0))
            merged[currency] = (had_total + total, had_things + things)
    return merged


def _walk(workspace_id: UUID, root_ids: list[UUID]):
    """``(root_id, id, kind)`` for each root itself and every Thing below it.

    ``kind`` says which branch a Thing hangs on: a slot of the root (a part,
    and so is everything below that part) or the root's plain contents.
    """

    start = select(
        Thing.id.label("root_id"),
        Thing.id.label("id"),
        literal_column(str(_SELF)).label("kind"),
    ).where(Thing.workspace_id == workspace_id, Thing.id.in_(root_ids))
    walk = start.cte("contents", recursive=True)
    child = aliased(Thing)
    # ``UNION``: a cycle in the table ends the walk (``tree``).
    return walk.union(
        select(
            walk.c.root_id,
            child.id,
            case(
                (walk.c.kind != literal_column(str(_SELF)), walk.c.kind),
                (child.slot_field_id.is_not(None), literal_column(str(_PART))),
                else_=literal_column(str(_INSIDE)),
            ),
        ).where(
            child.workspace_id == workspace_id,
            child.parent_id == walk.c.id,
        )
    )


async def contents_values(
    db: AsyncSession,
    workspace_id: UUID,
    root_ids: Iterable[UUID],
    *,
    first_currency: dict[UUID, str],
) -> dict[UUID, dict]:
    """What each of ``root_ids`` holds cost, in one query.

    ``parts`` adds up what fills the root's slots (with everything below
    them), ``inside`` everything else below it, ``total`` both; ``own`` is the
    root's own cost and ``with_self`` that plus ``total``. ``unpriced``
    counts owned Things below the root that nothing says a price of, Things
    without Purchase & warranty aside.
    Each list leads with the root's ``first_currency``.
    """

    ids = list(dict.fromkeys(root_ids))
    if not ids:
        return {}
    walk = _walk(workspace_id, ids)
    currency = case((costed(), cost_currency()), else_=None)
    rows = await db.execute(
        with_purchases(
            select(walk.c.root_id, walk.c.kind, currency, func.sum(cost()), counted()).join(
                Thing, Thing.id == walk.c.id
            )
        )
        # A Thing whose Purchase & warranty was switched off (a room, a
        # shelf) has no price by nature: it is not "without price".
        .where(
            Thing.workspace_id == workspace_id,
            owned(),
            costed() | Thing.purchase_shown,
        )
        .group_by(walk.c.root_id, walk.c.kind, currency)
    )
    groups: dict[UUID, dict[int, dict[str, tuple[Decimal, int]]]] = {
        root_id: {_SELF: {}, _PART: {}, _INSIDE: {}} for root_id in ids
    }
    unpriced = dict.fromkeys(ids, 0)
    for root_id, kind, code, total, things in rows:
        if code is None:
            if kind != _SELF:
                unpriced[root_id] += things
            continue
        groups[root_id][kind][code] = (Decimal(total), things)

    result: dict[UUID, dict] = {}
    for root_id in ids:
        first = first_currency.get(root_id)
        own, parts, inside = (
            groups[root_id][_SELF],
            groups[root_id][_PART],
            groups[root_id][_INSIDE],
        )
        total = _merge(parts, inside)

        def lines(group: dict[str, tuple[Decimal, int]], first: str | None = first) -> list[dict]:
            return currency_lines(((c, t, n) for c, (t, n) in group.items()), first)

        result[root_id] = {
            "parts": lines(parts),
            "inside": lines(inside),
            "total": lines(total),
            "own": lines(own),
            "with_self": lines(_merge(own, total)),
            "unpriced": unpriced[root_id],
        }
    return result
