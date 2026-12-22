"""What a card or a tile shows: the Things its search finds (``Searches``:
each search read once for a request, as the Things page reads it) counted,
added up or averaged by a field, the largest of them by it, the first of
them in the search's own sort, or in a format (``formats``).

By ``price``: a sum adds what was paid for each Thing (its purchases, as
``things.value`` counts them), an average and a top read the price of one; every
total is per currency, never converted, the default currency first. A top
by price ranks the Things priced in the default currency and counts the
others. By a number field (``class.field``): the values of the Things that have one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import thing_query
from app.application.dashboard import formats
from app.application.things import columns, presenters, value
from app.application.things.queries import filtered
from app.contracts.dashboard import PRICE, CardAggregate
from db.models import Thing, ThingFieldValue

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


class Searches:
    """The searches of one request, each read once (``thing_query.read``):
    a dashboard's cards and tiles often share one."""

    def __init__(self, db: AsyncSession, workspace_id: UUID) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self._read: dict[str, thing_query.Query | thing_query.QueryError] = {}

    async def read(self, text: str) -> thing_query.Query | None:
        """``text`` read (``None`` for an empty one: every Thing); a
        ``thing_query.QueryError`` where it does not read."""

        if not text:
            return None
        if text not in self._read:
            try:
                self._read[text] = await thing_query.read(self.db, self.workspace_id, text)
            except thing_query.QueryError as error:
                self._read[text] = error
        found = self._read[text]
        if isinstance(found, thing_query.QueryError):
            raise found
        return found

    async def ids(self, text: str) -> Select:
        """The ids of the Things ``text`` finds, as the Things page finds them."""

        return await filtered(select(Thing.id), self.db, self.workspace_id, q=await self.read(text))


def query_error(error: thing_query.QueryError) -> dict:
    return {"error": "query", "message": error.message, "start": error.start, "end": error.end}


def number_of(workspace_id: UUID, field: CardField):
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


def plain(amount: Decimal | float | None) -> Decimal | None:
    """A sum of a number field as it adds up, without the column's trailing zeros."""

    if amount is None:
        return None
    number = Decimal(amount)
    return number.quantize(Decimal(1)) if number == number.to_integral() else number.normalize()


async def card_result(
    searches: Searches,
    query: str,
    aggregate: CardAggregate,
    field: CardField | None,
    top_n: int | None,
    *,
    default_currency: str,
    today: date,
) -> dict:
    db, workspace_id = searches.db, searches.workspace_id
    try:
        ids = await searches.ids(query)
    except thing_query.QueryError as error:
        return query_error(error)
    in_list = (Thing.workspace_id == workspace_id) & Thing.id.in_(ids)
    things = (await db.execute(select(func.count()).where(in_list))).scalar_one()
    if aggregate == CardAggregate.COUNT:
        return {"things": things}
    if aggregate == CardAggregate.ROWS:
        return await formats.rows(searches, query, in_list, top_n or 0, things)
    if aggregate in formats.FORMATS:
        return await formats.format_result(
            searches, query, aggregate, in_list, top_n or 0, things, today
        )
    if field is None:
        return {"error": "field", "things": things}

    if aggregate == CardAggregate.TOP:
        return await _top(db, workspace_id, in_list, field, top_n or 0, default_currency, things)

    if field.is_price:
        if aggregate == CardAggregate.SUM:
            return {"things": things, **await _paid(db, in_list, default_currency)}
        rows = await db.execute(
            select(Thing.currency, func.avg(Thing.price), func.count())
            .where(in_list, value.priced())
            .group_by(Thing.currency)
        )
        lines = _lines(rows, default_currency)
        return {"things": things, "valued": sum(line["things"] for line in lines), "lines": lines}

    number = number_of(workspace_id, field)
    valued, total, average = (
        await db.execute(
            select(func.count(number), func.sum(number), func.avg(number)).where(in_list)
        )
    ).one()
    amount = total if aggregate == CardAggregate.SUM else _quantize(average)
    return {
        "things": things,
        "valued": valued,
        "amount": plain(amount),
        "unit": field.unit,
    }


def _lines(rows, default_currency: str) -> list[dict]:
    return [
        {"currency": line["currency"], "amount": line["total"], "things": line["things"]}
        for line in value.currency_lines(rows, default_currency)
    ]


async def _paid(db: AsyncSession, in_list, default_currency: str) -> dict:
    """What was paid for the Things, a line per currency, and how many of them
    have a price: one bought in two currencies is in both lines, once here."""

    currency = value.cost_currency()

    def over(*columns):
        return value.with_purchases(select(*columns).select_from(Thing)).where(
            in_list, value.costed()
        )

    rows = await db.execute(
        over(currency, func.sum(value.cost()), value.counted()).group_by(currency)
    )
    lines = _lines(rows, default_currency)
    valued = sum(line["things"] for line in lines)
    if len(lines) > 1:
        valued = (await db.execute(over(value.counted()))).scalar_one()
    return {"valued": valued, "lines": lines}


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
        ranked = number_of(workspace_id, field)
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
                "value": plain(amount) if not field.is_price else Decimal(amount),
                "currency": thing.currency if field.is_price else None,
            }
            for thing, amount in rows
        ],
        "others": others,
    }
