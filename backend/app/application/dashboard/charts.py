"""What a chart card shows: the Things its search finds, counted or added up
per week, month or year by when they were bought or added (a UTC day, as
``added:`` reads it), over the last ``steps`` of them, the current one last.

One statement per chart: the Things in the window grouped by their period
(``date_trunc`` on PostgreSQL, ``date()`` modifiers on SQLite) and, for a
price, by currency. A price adds up what was paid (``things.value``, as "What
it cost" does): by when they were bought, each purchase in the period of its
own day; by when they were added, all a Thing cost in the period it was. One
series per currency, never converted, the default currency first. A number
field adds up its values, a count the Things, bought on their latest purchase's
day.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import Date, DateTime, cast, func, select

from app.application import thing_query
from app.application.dashboard import aggregates
from app.application.things import value
from app.contracts.dashboard import ChartBy, ChartStep
from db.models import Thing


def _back(start: date, step: ChartStep, count: int) -> date:
    """The period ``count`` steps before the one starting at ``start``."""

    if step == ChartStep.WEEK:
        return start - timedelta(weeks=count)
    if step == ChartStep.MONTH:
        months = start.year * 12 + start.month - 1 - count
        return date(months // 12, months % 12 + 1, 1)
    return date(start.year - count, 1, 1)


def periods(step: ChartStep, steps: int, today: date) -> list[date]:
    """The first day of each of the last ``steps`` periods, oldest first:
    weeks from Monday, months from the 1st, years from 1 January."""

    if step == ChartStep.WEEK:
        current = today - timedelta(days=today.weekday())
    elif step == ChartStep.MONTH:
        current = today.replace(day=1)
    else:
        current = date(today.year, 1, 1)
    return [_back(current, step, count) for count in range(steps - 1, -1, -1)]


def _bucket(dialect: str, step: ChartStep, by: ChartBy, bought):
    """The first day of a Thing's period (``bought``: the day it was)."""

    if dialect == "postgresql":
        moment = (
            func.timezone("UTC", Thing.created_at)
            if by == ChartBy.ADDED
            else cast(bought, DateTime())
        )
        return cast(func.date_trunc(step.value, moment), Date)
    day = func.date(Thing.created_at if by == ChartBy.ADDED else bought)
    if step == ChartStep.WEEK:
        return func.date(day, "weekday 0", "-6 days")
    return func.date(day, "start of month" if step == ChartStep.MONTH else "start of year")


def _window(by: ChartBy, first: date, end: date, bought):
    if by == ChartBy.ADDED:
        start = datetime.combine(first, time.min, tzinfo=UTC)
        stop = datetime.combine(end, time.min, tzinfo=UTC)
        return (Thing.created_at >= start) & (Thing.created_at < stop)
    return (bought >= first) & (bought < end)


def _day(found: object) -> date:
    return found if isinstance(found, date) else date.fromisoformat(str(found)[:10])


async def chart_result(
    searches: aggregates.Searches,
    query: str,
    *,
    by: ChartBy,
    step: ChartStep,
    steps: int,
    field: aggregates.CardField | None,
    default_currency: str,
    today: date | None = None,
) -> dict:
    """``periods`` (each one's first day) and ``series``: one per currency for
    a price, else one; each with a value per period and its ``total``.
    ``things``: those the window holds (with a price or a value, for a sum)."""

    db, workspace_id = searches.db, searches.workspace_id
    try:
        ids = await searches.ids(query)
    except thing_query.QueryError as error:
        return aggregates.query_error(error)
    starts = periods(step, steps, today or datetime.now(UTC).date())
    end = _back(starts[-1], step, -1)
    at = {start: index for index, start in enumerate(starts)}
    paid = field is not None and field.is_price
    bought = value.cost_day() if paid else Thing.purchased_at
    bucket = _bucket(db.get_bind().dialect.name, step, by, bought).label("bucket")
    where = [
        Thing.workspace_id == workspace_id,
        Thing.id.in_(ids),
        _window(by, starts[0], end, bought),
    ]

    if paid:
        code = value.cost_currency()

        def over(*columns):
            return value.with_purchases(select(*columns).select_from(Thing)).where(
                *where, value.costed()
            )

        series: dict[str, list[Decimal]] = {}
        for found, currency, total in await db.execute(
            over(bucket, code, func.sum(value.cost())).group_by(bucket, code)
        ):
            values = series.setdefault(currency, [Decimal("0.00")] * steps)
            values[at[_day(found)]] += Decimal(total).quantize(value.CENT)
        # A Thing bought twice is one Thing, in two periods or two currencies too.
        counted: dict[str, int] = dict(
            (await db.execute(over(code, value.counted()).group_by(code))).all()
        )
        things = sum(counted.values())
        if len(counted) > 1:
            things = (await db.execute(over(value.counted()))).scalar_one()
        if not series:
            series[default_currency] = [Decimal("0.00")] * steps
        order = sorted(
            series,
            key=lambda one: (one != default_currency, -counted.get(one, 0), one),
        )
        return {
            "periods": starts,
            "things": things,
            "series": [
                {
                    "currency": currency,
                    "values": series[currency],
                    "total": sum(series[currency], Decimal("0.00")),
                    "things": counted.get(currency, 0),
                }
                for currency in order
            ],
        }

    if field is None:
        measure = func.count()
    else:
        number = aggregates.number_of(workspace_id, field)
        measure = func.sum(number)
        where.append(number.is_not(None))
    values: list[Decimal | int] = [0] * steps
    things = 0
    rows = await db.execute(select(bucket, measure, func.count()).where(*where).group_by(bucket))
    for found, amount, count in rows:
        values[at[_day(found)]] += amount if field is None else Decimal(amount)
        things += count
    if field is not None:
        values = [aggregates.plain(Decimal(one)) for one in values]
    return {
        "periods": starts,
        "things": things,
        "series": [
            {
                "currency": None,
                "unit": field.unit if field else None,
                "values": values,
                "total": sum(values) if field is None else aggregates.plain(sum(values)),
                "things": things,
            }
        ],
    }
