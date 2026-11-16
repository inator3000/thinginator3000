"""What a list card shows: the Things of its list (exactly the list's: a
dynamic list's search and filters, a static list's picked Things, with no
status of its own added, so a wishlist counts what is wanted) counted, added
up or averaged by a field, or the largest of them by it.

By ``price``: a sum adds what each Thing cost (its price times its quantity,
as "What it cost" does), an average and a top read the price of one; every
total is per currency, never converted, the default currency first. A top
by price ranks the Things priced in the default currency and counts the
others. By a number field (``class.field``): the values of the Things that have one.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import thing_query
from app.application.things import columns, presenters, value
from app.application.things.queries import filtered
from app.contracts.dashboard import PRICE, CardAggregate
from app.contracts.lists import ListKind
from db.models import ListItem, Thing, ThingFieldValue, ThingList

# An average as a card shows it: to the cent, or to the hundredth of a unit.
HUNDREDTH = Decimal("0.01")


@dataclass(frozen=True)
class CardField:
    """What a card adds up by: the price, or a number field of a class."""

    label: str
    unit: str | None = None
    field_id: UUID | None = None

    @property
    def is_price(self) -> bool:
        return self.field_id is None


PRICE_FIELD = CardField("Price")


def find_field(catalog: thing_query.Catalog, path: str) -> CardField | None:
    """The field ``path`` names as a sort key does: ``price``, or a number field
    as ``class.field`` (any case, a name's spaces as ``_``); ``None`` for
    another field, a slot, or a name the workspace has no field for."""

    if path.casefold() == PRICE:
        return PRICE_FIELD
    if not columns.is_field_path(path):
        return None
    found = thing_query.find_path(catalog, path)
    if found is None or found[1].type != "number":
        return None
    _cls, item = found
    return CardField(item.name, item.unit, item.id)


def names_field(path: str | None) -> bool:
    """Whether reading ``path`` needs the workspace's classes."""

    return path is not None and path.casefold() != PRICE


async def list_thing_ids(db: AsyncSession, workspace_id: UUID, the_list: ThingList) -> Select:
    """The ids of the list's Things; a ``thing_query.QueryError`` where a
    dynamic list's search no longer reads."""

    if the_list.kind == ListKind.STATIC:
        return select(ListItem.thing_id).where(
            ListItem.workspace_id == workspace_id, ListItem.list_id == the_list.id
        )
    return await filtered(
        select(Thing.id),
        db,
        workspace_id,
        q=the_list.q,
        within=the_list.place_id,
        statuses=[the_list.status] if the_list.status else None,
        tag=the_list.tag,
    )


def _number(workspace_id: UUID, field: CardField):
    """The field's value of a Thing, ``NULL`` where it has none (a Thing
    without the class has none: its values go with the class)."""

    return (
        select(ThingFieldValue.number_value)
        .where(
            ThingFieldValue.workspace_id == workspace_id,
            ThingFieldValue.thing_id == Thing.id,
            ThingFieldValue.field_id == field.field_id,
        )
        .scalar_subquery()
    )


def _quantize(amount: Decimal | float | None) -> Decimal | None:
    return None if amount is None else Decimal(amount).quantize(HUNDREDTH)


def _plain(amount: Decimal | float | None) -> Decimal | None:
    """A sum of a number field as it adds up, without the column's trailing zeros."""

    if amount is None:
        return None
    number = Decimal(amount)
    return number.quantize(Decimal(1)) if number == number.to_integral() else number.normalize()


async def card_result(
    db: AsyncSession,
    workspace_id: UUID,
    the_list: ThingList,
    aggregate: CardAggregate,
    field: CardField | None,
    top_n: int | None,
    *,
    default_currency: str,
) -> dict:
    try:
        ids = await list_thing_ids(db, workspace_id, the_list)
    except thing_query.QueryError:
        return {"error": "query"}
    in_list = (Thing.workspace_id == workspace_id) & Thing.id.in_(ids)
    things = (await db.execute(select(func.count()).where(in_list))).scalar_one()
    if aggregate == CardAggregate.COUNT:
        return {"things": things}
    if field is None:
        return {"error": "field", "things": things}

    if aggregate == CardAggregate.TOP:
        return await _top(db, workspace_id, in_list, field, top_n or 0, default_currency, things)

    if field.is_price:
        amount = value.cost() if aggregate == CardAggregate.SUM else Thing.price
        reduce = func.sum if aggregate == CardAggregate.SUM else func.avg
        rows = await db.execute(
            select(Thing.currency, reduce(amount), func.count())
            .where(in_list, value.priced())
            .group_by(Thing.currency)
        )
        lines = [
            {"currency": line["currency"], "amount": line["total"], "things": line["things"]}
            for line in value.currency_lines(rows, default_currency)
        ]
        return {"things": things, "valued": sum(line["things"] for line in lines), "lines": lines}

    number = _number(workspace_id, field)
    valued, total, average = (
        await db.execute(
            select(func.count(number), func.sum(number), func.avg(number)).where(in_list)
        )
    ).one()
    amount = total if aggregate == CardAggregate.SUM else _quantize(average)
    return {
        "things": things,
        "valued": valued,
        "amount": _plain(amount),
        "unit": field.unit,
    }


async def _top(
    db: AsyncSession,
    workspace_id: UUID,
    in_list,
    field: CardField,
    top_n: int,
    default_currency: str,
    things: int,
) -> dict:
    others = None
    if field.is_price:
        ranked = Thing.price
        where = (in_list, value.priced(), Thing.currency == default_currency)
        others = (
            await db.execute(
                select(func.count()).where(
                    in_list, value.priced(), Thing.currency != default_currency
                )
            )
        ).scalar_one()
    else:
        ranked = _number(workspace_id, field)
        where = (in_list, ranked.is_not(None))
    rows = list(
        await db.execute(
            select(Thing, ranked)
            .where(*where)
            .options(selectinload(Thing.tags))
            .order_by(ranked.desc(), Thing.name_key, Thing.id)
            .limit(top_n)
        )
    )
    summaries = await presenters.summaries(db, workspace_id, [thing for thing, _ in rows])
    by_id = {summary["id"]: summary for summary in summaries}
    return {
        "things": things,
        "rows": [
            {
                "thing": by_id[thing.id],
                "value": _plain(amount) if not field.is_price else Decimal(amount),
                "currency": thing.currency if field.is_price else None,
            }
            for thing, amount in rows
        ],
        "others": others,
    }
