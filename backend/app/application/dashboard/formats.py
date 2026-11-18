"""What a query card in a built-in card's format shows, of the Things its
search finds: the built-in card's figures for any search. With the search a
built-in card is made with (``builtins``) it shows what that card showed
(``GET /api/dashboard``).

- ``tiles``: the first ``top_n`` of them, as photo tiles.
- ``places``: the first ``top_n`` of them, each with a few of the Things
  directly inside (by name) and how many are inside at all.
- ``warranty``: the first ``top_n`` of them, each with its warranty's end;
  none where the workspace hides "Warranty until", as the Thing page does.
  A search without a ``warranty:`` term lists the workspace's own window
  (ending within ``warranty_soon_days``, or ended within
  ``warranty_ended_days``), read each time, so Settings reaches the card.
- ``due``: their maintenance planned on or before 30 days from today (overdue
  ones too), soonest first, the first ``top_n`` of it, and how much is due
  and overdue.
- ``missing``: those with a required field left empty or a slot short of its
  minimum, the first ``top_n`` (newest first without a ``sort:``).
- ``classes``: the workspace's classes, each with how many of them are in
  it, most first, the first ``top_n`` of them.
"""

from __future__ import annotations

from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.application.classes import state as class_state
from app.application.thing_query import Condition, Query, walk
from app.application.thing_query.compiler import term_key
from app.application.things import presenters, tree
from app.application.things.queries import (
    MAINTENANCE_AHEAD_DAYS,
    THING_ORDERS,
    order_by,
    query_order,
)
from app.contracts.dashboard import CardAggregate
from app.contracts.things import SortDirection, ThingSort
from db.models import Thing, ThingClass, ThingClassLink, ThingMaintenance, Workspace

FORMATS = frozenset(
    {
        CardAggregate.TILES,
        CardAggregate.PLACES,
        CardAggregate.WARRANTY,
        CardAggregate.DUE,
        CardAggregate.MISSING,
        CardAggregate.CLASSES,
    }
)
# The Things a place's row names of those directly inside it.
PREVIEW_SHOWN = 3
NEWEST_FIRST = THING_ORDERS[ThingSort.ADDED, SortDirection.DESC]
BY_NAME = THING_ORDERS[ThingSort.NAME, SortDirection.ASC]


async def rows(searches, query: str, where, top_n: int, things: int, *, fallback=BY_NAME) -> dict:
    """The first ``top_n`` Things of ``where`` in the search's own sort
    (``sort:``), else in ``fallback`` (by name)."""

    read = await searches.read(query)
    terms = read.sorts() if read else []
    order = query_order(terms, searches.workspace_id) if terms else fallback
    found = list(
        (
            await searches.db.execute(
                select(Thing)
                .where(where)
                .options(selectinload(Thing.tags))
                .order_by(*order_by(order))
                .limit(top_n)
            )
        )
        .scalars()
        .all()
    )
    summaries = await presenters.summaries(searches.db, searches.workspace_id, found)
    return {"things": things, "rows": [{"thing": summary} for summary in summaries]}


async def format_result(
    searches, query: str, aggregate: CardAggregate, in_list, top_n: int, things: int, today: date
) -> dict:
    db, workspace_id = searches.db, searches.workspace_id
    if aggregate == CardAggregate.TILES:
        return await rows(searches, query, in_list, top_n, things)
    if aggregate == CardAggregate.PLACES:
        result = await rows(searches, query, in_list, top_n, things)
        await _inside(db, workspace_id, result["rows"])
        return result
    if aggregate == CardAggregate.WARRANTY:
        soon, ended = (
            await db.execute(
                select(Workspace.warranty_soon_days, Workspace.warranty_ended_days).where(
                    Workspace.id == workspace_id
                )
            )
        ).one()
        if "warranty_until" in await class_state.hidden_columns(db, workspace_id):
            return {"things": things, "rows": [], "soon_days": soon}
        if _names_warranty(await searches.read(query)):
            return {**await rows(searches, query, in_list, top_n, things), "soon_days": soon}
        in_window = in_list & Thing.warranty_until.between(
            today - timedelta(days=ended), today + timedelta(days=soon)
        )
        count = (await db.execute(select(func.count()).where(in_window))).scalar_one()
        result = await rows(searches, query, in_window, top_n, count)
        # The window as a search term: the card opens its search with it.
        return {**result, "soon_days": soon, "window": f"warranty:-{ended}d..+{soon}d"}
    if aggregate == CardAggregate.DUE:
        return await _due(db, workspace_id, in_list, top_n, things, today)
    if aggregate == CardAggregate.MISSING:
        attention = in_list & class_state.needs_attention_clause(workspace_id)
        count = (await db.execute(select(func.count()).where(attention))).scalar_one()
        result = await rows(searches, query, attention, top_n, count, fallback=NEWEST_FIRST)
        result["has_classes"] = await _class_count(db, workspace_id) > 0
        return result
    return await _classes(db, workspace_id, in_list, top_n, things)


def _names_warranty(read: Query | None) -> bool:
    """Whether the search has a term of its own on the warranty's end, however
    it is written (``warranty:``, ``purchase.warranty_until:``), as the query
    language resolves it."""

    if read is None or read.node is None:
        return False
    return any(
        isinstance(item, Condition) and term_key(item, read.catalog) == "warranty"
        for item in walk(read.node)
    )


async def _inside(db, workspace_id: UUID, rows: list[dict]) -> None:
    """Each place row's few Things directly inside, by name, and how many are inside."""

    ids = [row["thing"]["id"] for row in rows]
    if not ids:
        return
    rank = (
        func.row_number()
        .over(partition_by=Thing.parent_id, order_by=(Thing.name_key, Thing.id))
        .label("rank")
    )
    ranked = (
        select(Thing.parent_id, Thing.name, rank)
        .where(Thing.workspace_id == workspace_id, Thing.parent_id.in_(ids))
        .subquery()
    )
    preview: dict[UUID, list[str]] = {thing_id: [] for thing_id in ids}
    for parent_id, name in await db.execute(
        select(ranked.c.parent_id, ranked.c.name)
        .where(ranked.c.rank <= PREVIEW_SHOWN)
        .order_by(ranked.c.parent_id, ranked.c.rank)
    ):
        preview[parent_id].append(name)
    descendants = await tree.descendants_counts(db, workspace_id, ids)
    for row in rows:
        thing_id = row["thing"]["id"]
        row["preview"] = preview[thing_id]
        row["descendants"] = descendants[thing_id]


async def _due(db, workspace_id: UUID, in_list, top_n: int, things: int, today: date) -> dict:
    planned = (
        ThingMaintenance.workspace_id == workspace_id,
        ThingMaintenance.done_on.is_(None),
        ThingMaintenance.skipped_on.is_(None),
        ThingMaintenance.scheduled_on <= today + timedelta(days=MAINTENANCE_AHEAD_DAYS),
        in_list,
    )
    joined = select(ThingMaintenance, Thing).join(
        Thing,
        (Thing.id == ThingMaintenance.thing_id)
        & (Thing.workspace_id == ThingMaintenance.workspace_id),
    )
    due_rows = joined.where(*planned).subquery()
    due, overdue = (
        await db.execute(select(func.count(), func.count().filter(due_rows.c.scheduled_on < today)))
    ).one()
    found = list(
        await db.execute(
            joined.where(*planned)
            .options(selectinload(Thing.tags))
            .order_by(ThingMaintenance.scheduled_on, ThingMaintenance.id)
            .limit(top_n)
        )
    )
    summaries = await presenters.summaries(
        db, workspace_id, list({thing.id: thing for _entry, thing in found}.values())
    )
    by_id = {summary["id"]: summary for summary in summaries}
    return {
        "things": things,
        "due": due,
        "overdue": overdue,
        "entries": [
            {
                "id": entry.id,
                "title": entry.title,
                "scheduled_on": entry.scheduled_on,
                "cost": entry.cost,
                "currency": entry.currency,
                "thing": by_id[thing.id],
            }
            for entry, thing in found
        ],
    }


def _own_classes(workspace_id: UUID):
    # The workspace's own classes: a built-in one (Purchase…) is not listed.
    return (ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None))


async def _class_count(db, workspace_id: UUID) -> int:
    return (await db.execute(select(func.count()).where(*_own_classes(workspace_id)))).scalar_one()


async def _classes(db, workspace_id: UUID, in_list, top_n: int, things: int) -> dict:
    inside = (
        select(ThingClassLink.class_id, func.count().label("things"))
        .join(
            Thing,
            (Thing.id == ThingClassLink.thing_id)
            & (Thing.workspace_id == ThingClassLink.workspace_id),
        )
        .where(ThingClassLink.workspace_id == workspace_id, in_list)
        .group_by(ThingClassLink.class_id)
        .subquery()
    )
    count = func.coalesce(inside.c.things, 0)
    found = await db.execute(
        select(ThingClass.id, ThingClass.name, count)
        .outerjoin(inside, inside.c.class_id == ThingClass.id)
        .where(*_own_classes(workspace_id))
        .order_by(count.desc(), ThingClass.name_key)
        .limit(top_n)
    )
    return {
        "things": things,
        "classes": [
            {"id": class_id, "name": name, "things": number} for class_id, name, number in found
        ],
        "class_count": await _class_count(db, workspace_id),
    }
