"""Starting a CSV export: what it lists, read a page at a time.

The first page is read before the first byte, so a query that does not read
or a place the workspace does not have is answered as an error, not as a
broken file. Each page is read in a transaction of its own that is closed
before the page is sent: none stays open while a slow client reads. So the
file is no snapshot: a Thing is listed at most once, but one whose place in
the order moves back past the page already sent while the file is read (a
rename under the name sort) is not listed at all, nor counted in the totals.

A client that goes away ends the file between two pages: a page's read (at
most ``PAGE`` Things) is finished first, never cut off halfway on its
connection.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import anyio
from inator_backend_kit import close_clean_read_transaction
from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import thing_query
from app.application.classes import state
from app.application.errors import thing_not_found
from app.application.exports.csv_table import Table, table
from app.application.settings.commands import default_currency
from app.application.things import presenters, queries, value
from db.models import Thing

# Things read for one chunk of the CSV. Each page walks the places above its
# Things and reads their classes again, so a large workspace reads faster in
# larger pages; all of one is in memory at a time.
PAGE = 1000


@dataclass(frozen=True)
class CsvExport:
    table: Table
    pages: AsyncIterator[list[dict]]
    file_name: str
    currency: str


def _file_name(stem: str) -> str:
    day = datetime.now(UTC).date().isoformat()
    safe = "".join(char if char.isalnum() or char in " -_" else " " for char in stem)
    return f"{' '.join(safe.split())[:80] or 'things'} {day}.csv"


async def _prepared(
    columns: list[str] | None, workspace_id: UUID, db: AsyncSession
) -> tuple[Table, str]:
    catalog = await thing_query.load_catalog(db, workspace_id)
    hidden = await state.hidden_columns(db, workspace_id)
    return table(columns, catalog, hidden), await default_currency(db, workspace_id)


async def _costed(page: dict, workspace_id: UUID, db: AsyncSession, currency: str) -> dict:
    """The page's Things with what each cost, per currency (``value.costs``);
    a price that names no currency is in the workspace's."""

    things = page["items"]
    costs = await value.costs(db, workspace_id, [thing["id"] for thing in things])
    for thing in things:
        if thing["price"] is not None and not thing["currency"]:
            thing["currency"] = currency
            costs[thing["id"]] = costs[thing["id"]] or {
                currency: thing["price"] * thing["quantity"]
            }
        thing["costs"] = costs[thing["id"]]
    return page


async def _paged(
    first: dict,
    more: Callable[[str], Awaitable[dict]],
    db: AsyncSession,
) -> AsyncIterator[list[dict]]:
    seen: set[UUID] = set()
    page = first
    with anyio.CancelScope(shield=True):
        await close_clean_read_transaction(db)
    while True:
        items = [item for item in page["items"] if item["id"] not in seen]
        seen.update(item["id"] for item in items)
        yield items
        if not page["has_more"] or not page["next_cursor"]:
            return
        with anyio.CancelScope(shield=True):
            page = await more(page["next_cursor"])
            await close_clean_read_transaction(db)


async def list_export(
    list_query: dict,
    columns: list[str] | None,
    workspace: OperationContext,
    db: AsyncSession,
) -> CsvExport:
    """The Things ``GET /things`` lists with ``list_query``, every page of
    them; under ``within`` the file is named after that place."""

    workspace_id = workspace.workspace_id
    stem = "things"
    if list_query.get("within") is not None:
        stem = (await queries.get_owned_thing(db, workspace_id, list_query["within"])).name
    csv_table, currency = await _prepared(columns, workspace_id, db)

    async def read(cursor: str | None) -> dict:
        page = await queries.list_things(
            **list_query,
            fields=csv_table.field_paths,
            limit=PAGE,
            cursor=cursor,
            # The file says no total: counting every page would read it all each time.
            counted=False,
            workspace=workspace,
            db=db,
        )
        return await _costed(page, workspace_id, db, currency)

    first = await read(None)
    return CsvExport(csv_table, _paged(first, read, db), _file_name(stem), currency)


async def picked_export(
    ids: list[UUID],
    columns: list[str] | None,
    workspace: OperationContext,
    db: AsyncSession,
) -> CsvExport:
    """The Things picked, in the order given; one the workspace does not have
    fails it whole (thing.not_found)."""

    workspace_id = workspace.workspace_id
    csv_table, currency = await _prepared(columns, workspace_id, db)
    rows = await db.execute(
        select(Thing)
        .options(selectinload(Thing.tags))
        .where(Thing.workspace_id == workspace_id, Thing.id.in_(ids))
    )
    found = {thing.id: thing for thing in rows.scalars()}
    if len(found) != len(ids):
        raise thing_not_found()
    things = [found[thing_id] for thing_id in ids]
    items = await presenters.summaries(db, workspace_id, things, csv_table.field_paths)
    page = {"items": items, "has_more": False, "next_cursor": None}
    await _costed(page, workspace_id, db, currency)

    async def nothing_more(_cursor: str) -> dict:
        raise AssertionError("one page")

    stem = f"{len(ids)} things" if len(ids) > 1 else things[0].name
    return CsvExport(csv_table, _paged(page, nothing_more, db), _file_name(stem), currency)
