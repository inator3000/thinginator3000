"""What Things cost: one rule for the dashboard's "What it cost" and for the
value of what a Thing holds.

A Thing counts when it is owned and has a price with a currency. The price is
what one of it cost, so it counts times the Thing's quantity (three batteries
at ₴420 add ₴1,260, as Homebox counts them), and currencies are never
converted: every total is per currency. ``things`` in a line counts Things,
not pieces.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.application.things.tree import MAX_DEPTH
from app.contracts.things import ThingStatus
from db.models import Thing

CENT = Decimal("0.01")

# Where a Thing sits relative to the Thing whose value is asked for.
_SELF, _PART, _INSIDE = 0, 1, 2


def owned():
    return Thing.status == ThingStatus.OWNED.value


def priced():
    return Thing.price.is_not(None) & Thing.currency.is_not(None)


def cost():
    """What a priced Thing adds to a total: its price times its quantity."""

    return Thing.price * Thing.quantity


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
        literal_column("0").label("depth"),
    ).where(Thing.workspace_id == workspace_id, Thing.id.in_(root_ids))
    walk = start.cte("contents", recursive=True)
    child = aliased(Thing)
    return walk.union_all(
        select(
            walk.c.root_id,
            child.id,
            case(
                (walk.c.kind != literal_column(str(_SELF)), walk.c.kind),
                (child.slot_field_id.is_not(None), literal_column(str(_PART))),
                else_=literal_column(str(_INSIDE)),
            ),
            walk.c.depth + literal_column("1"),
        ).where(
            child.workspace_id == workspace_id,
            child.parent_id == walk.c.id,
            walk.c.depth < MAX_DEPTH,
        )
    )


async def contents_values(
    db: AsyncSession,
    workspace_id: UUID,
    root_ids: Iterable[UUID],
    *,
    first_currency: dict[UUID, str],
) -> dict[UUID, dict]:
    """What each of ``root_ids`` holds is worth, in one query.

    ``parts`` adds up what fills the root's slots (with everything below
    them), ``inside`` everything else below it, ``total`` both; ``own`` is the
    root's own cost (its price times its quantity) and ``with_self`` that plus ``total``. ``unpriced``
    counts owned Things below the root that have no price, places and Things
    without Purchase & warranty aside.
    Each list leads with the root's ``first_currency``.
    """

    ids = list(dict.fromkeys(root_ids))
    if not ids:
        return {}
    walk = _walk(workspace_id, ids)
    currency = case((priced(), Thing.currency), else_=None)
    rows = await db.execute(
        select(walk.c.root_id, walk.c.kind, currency, func.sum(cost()), func.count())
        .join(Thing, Thing.id == walk.c.id)
        # A room or a shelf has no price by nature, nor has a Thing whose
        # Purchase & warranty was removed: neither is "without price".
        .where(
            Thing.workspace_id == workspace_id,
            owned(),
            priced() | (~Thing.is_place & Thing.purchase_shown),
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
