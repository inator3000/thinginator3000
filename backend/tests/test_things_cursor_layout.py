"""A page cursor across a change of how the list shows: ``layout:`` says how
the Things page shows what the rest of the query finds, so a cursor of one
layout goes on in another. What the query finds, or its order, still binds it.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio

QUERY = "status:owned sort:added:desc"


async def _things(alice, count: int) -> list[str]:
    names = [f"Thing {at:02}" for at in range(count)]
    for name in names:
        await alice.thing(name)
    return names


async def _page(alice, q: str, cursor: str | None = None, **query) -> dict:
    return await alice.ok("GET", "/api/things", q=q, limit=2, cursor=cursor, **query)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (f"{QUERY} layout:cards", f"{QUERY} layout:table"),
        (f"{QUERY} layout:tree", QUERY),
        (QUERY, f"layout:table {QUERY}"),
        (f"{QUERY} layout:table", f"{QUERY} layout:table layout:any"),
    ],
)
async def test_a_cursor_goes_on_when_only_the_layout_changes(api_database, before, after) -> None:
    alice = await member(api_database, "cursor-layout")
    names = await _things(alice, 5)

    first = await _page(alice, before, sort="name", direction="asc")
    assert first["has_more"]
    second = await _page(alice, after, first["next_cursor"], sort="name", direction="asc")

    # Newest first, as the query's own sort says, on from where the first page ended.
    listed = [item["name"] for item in first["items"] + second["items"]]
    assert listed == list(reversed(names))[:4]


@pytest.mark.parametrize(
    "after",
    [
        "status:owned sort:added:asc layout:table",
        "status:owned sort:name layout:table",
        "status:any sort:added:desc layout:table",
        "status:owned layout:table",
    ],
)
async def test_a_cursor_still_does_not_cross_a_change_of_what_is_found_or_its_order(
    api_database, after
) -> None:
    alice = await member(api_database, "cursor-layout-other")
    await _things(alice, 3)

    first = await _page(alice, f"{QUERY} layout:cards")
    status, body, _ = await alice.call(
        "GET", "/api/things", q=after, limit=2, cursor=first["next_cursor"]
    )
    assert status == 400, body
    assert body["detail"]["code"].startswith("cursor_"), body


async def test_the_querys_sort_orders_every_page_whatever_sort_is_sent_beside_it(
    api_database,
) -> None:
    alice = await member(api_database, "cursor-sort-mix")
    names = await _things(alice, 5)

    seen: list[str] = []
    cursor = None
    while True:
        page = await _page(alice, f"{QUERY} layout:table", cursor, sort="name", direction="asc")
        seen += [item["name"] for item in page["items"]]
        cursor = page["next_cursor"]
        if not page["has_more"]:
            break
    assert seen == list(reversed(names))
