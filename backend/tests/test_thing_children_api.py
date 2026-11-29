"""What several Things hold, in one request (``GET /api/things/children``):
the tree opens many at once with it.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database (the release gate's PostgreSQL leg).
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.application.things.queries import MAX_CHILDREN, MAX_PARENTS
from tests.things_support import member

pytestmark = pytest.mark.asyncio

KEPT = "status=owned&status=wanted"


def _children(*ids: str, extra: str = "") -> str:
    return "/api/things/children?" + "&".join(
        [*(f"parent_id={one}" for one in ids), *([extra] if extra else [])]
    )


def _names(page: dict) -> list[str]:
    return [item["name"] for item in page["items"]]


async def _homelab(alice) -> dict:
    """Rack > (hulk > 3 parts, one gone; nas > 1 part); Shelf (empty)."""

    rack = await alice.thing("Rack", is_place=True)
    hulk = await alice.thing("hulk", parent_id=rack["id"])
    nas = await alice.thing("nas", parent_id=rack["id"])
    for name in ("SSD", "CPU", "RAM"):
        await alice.thing(name, parent_id=hulk["id"])
    old = await alice.thing("Old PSU", parent_id=hulk["id"])
    await alice.ok("PATCH", f"/api/things/{old['id']}", {"status": "gone"})
    await alice.thing("Disk", parent_id=nas["id"])
    shelf = await alice.thing("Shelf", is_place=True)
    return {"rack": rack, "hulk": hulk, "nas": nas, "shelf": shelf}


async def test_each_parent_holds_what_its_own_contents_list_shows(api_database) -> None:
    alice = await member(api_database, "alice")
    lab = await _homelab(alice)
    ids = [lab["hulk"]["id"], lab["nas"]["id"], lab["shelf"]["id"], lab["rack"]["id"]]

    batch = await alice.ok("GET", _children(*ids, extra=f"{KEPT}&limit=2"))

    # In the order asked, each the page its single list answers.
    assert [page["parent_id"] for page in batch["parents"]] == ids
    for page in batch["parents"]:
        single = await alice.ok(
            "GET",
            f"/api/things?parent_id={page['parent_id']}&{KEPT}&sort=name&direction=asc&limit=2",
        )
        assert page["items"] == single["items"]
        assert (page["total"], page["has_more"]) == (single["total"], single["has_more"])
    hulk = batch["parents"][0]
    # The gone part is left out as there.
    assert (_names(hulk), hulk["total"], hulk["has_more"]) == (["CPU", "RAM"], 3, True)
    assert [step["name"] for step in hulk["items"][0]["path"]] == ["Rack", "hulk"]
    assert (hulk["items"][0]["inside_count"], batch["parents"][3]["items"][0]["inside_count"]) == (
        0,
        3,
    )
    assert (batch["parents"][2]["items"], batch["parents"][2]["total"]) == ([], 0)

    # Its cursor goes on in the single list, to the rest of that parent's.
    rest = await alice.ok(
        "GET",
        f"/api/things?parent_id={lab['hulk']['id']}&{KEPT}&sort=name&direction=asc"
        f"&limit=2&cursor={hulk['next_cursor']}",
    )
    assert (_names(rest), rest["has_more"]) == (["SSD"], False)

    # Without a status filter the gone one is there too, as in the single list.
    every = await alice.ok("GET", _children(lab["hulk"]["id"]))
    assert _names(every["parents"][0]) == ["CPU", "Old PSU", "RAM", "SSD"]


async def test_a_parent_of_another_workspace_holds_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    lab = await _homelab(alice)
    bobs = await bob.thing("Bob's box", is_place=True)
    await bob.thing("Bob's secret", parent_id=bobs["id"])
    unknown = str(uuid4())

    batch = await alice.ok(
        "GET", _children(lab["nas"]["id"], bobs["id"], unknown, lab["nas"]["id"])
    )

    # Named twice, listed once; another workspace's and a missing one are empty.
    assert [(p["parent_id"], _names(p), p["total"]) for p in batch["parents"]] == [
        (lab["nas"]["id"], ["Disk"], 1),
        (bobs["id"], [], 0),
        (unknown, [], 0),
    ]
    theirs = await bob.ok("GET", _children(lab["hulk"]["id"]))
    assert theirs["parents"][0]["items"] == []


async def test_how_many_parents_one_request_opens_is_bounded(api_database) -> None:
    alice = await member(api_database, "alice")
    lab = await _homelab(alice)
    most = [lab["hulk"]["id"], *(str(uuid4()) for _ in range(MAX_PARENTS - 1))]

    batch = await alice.ok("GET", _children(*most))
    assert len(batch["parents"]) == MAX_PARENTS
    assert _names(batch["parents"][0]) == ["CPU", "Old PSU", "RAM", "SSD"]

    status, _body, _ = await alice.call("GET", _children(*most, str(uuid4())))
    assert status == 422
    status, _body, _ = await alice.call("GET", "/api/things/children")
    assert status == 422
    status, _body, _ = await alice.call("GET", _children(lab["hulk"]["id"], extra="limit=201"))
    assert status == 422
    # And how many it lists in all: the default limit lets the most parents come.
    per_parent = MAX_CHILDREN // MAX_PARENTS
    batch = await alice.ok("GET", _children(*most, extra=f"limit={per_parent}"))
    assert len(batch["parents"]) == MAX_PARENTS
    status, body, _ = await alice.call("GET", _children(*most, extra=f"limit={per_parent + 1}"))
    assert (status, body["detail"]["code"]) == (422, "thing.children_too_many")
    # A parent named twice counts once.
    twice = _children(*most[:50], *most[:50], extra=f"limit={2 * per_parent}")
    assert len((await alice.ok("GET", twice))["parents"]) == 50


async def test_each_parent_holds_its_contents_in_the_order_its_search_says(api_database) -> None:
    alice = await member(api_database, "alice")
    lab = await _homelab(alice)
    for name, price in (("SSD", "120"), ("CPU", "300"), ("RAM", "80")):
        part = next(
            item
            for item in (await alice.ok("GET", f"/api/things?parent_id={lab['hulk']['id']}"))[
                "items"
            ]
            if item["name"] == name
        )
        await alice.ok("PATCH", f"/api/things/{part['id']}", {"price": price, "currency": "EUR"})
    ids = [lab["hulk"]["id"], lab["nas"]["id"]]
    q = "sort:price:desc"

    batch = await alice.ok("GET", _children(*ids, extra=f"{KEPT}&limit=2&q={q}"))

    # The tree's contents follow the page's sort: the dearest first, not by name.
    hulk, nas = batch["parents"]
    assert (_names(hulk), hulk["total"], hulk["has_more"]) == (["CPU", "SSD"], 3, True)
    assert _names(nas) == ["Disk"]
    # Each the page its single list answers with the same search.
    single = await alice.ok(
        "GET", f"/api/things?parent_id={lab['hulk']['id']}&{KEPT}&limit=2&q={q}"
    )
    assert hulk["items"] == single["items"]
    # Its cursor goes on in that list, in that order.
    rest = await alice.ok(
        "GET",
        f"/api/things?parent_id={lab['hulk']['id']}&{KEPT}&limit=2&q={q}"
        f"&cursor={hulk['next_cursor']}",
    )
    assert (_names(rest), rest["has_more"]) == (["RAM"], False)
    # By name, the other way: as the single list says it too.
    down = await alice.ok("GET", _children(lab["hulk"]["id"], extra=f"{KEPT}&q=sort:name:desc"))
    assert _names(down["parents"][0]) == ["SSD", "RAM", "CPU"]
    # A search that does not read answers as there.
    status, body, _ = await alice.call(
        "GET", _children(lab["hulk"]["id"], extra="q=sort:nosuchfield.x(")
    )
    assert (status, body["detail"]["code"]) == (422, "thing.query_invalid")


async def test_each_parent_holds_its_contents_in_a_total_order_its_search_says(
    api_database,
) -> None:
    """Rei, #473 r1: the tree asks a parent's contents in the page's ``sort:``,
    ``total(...)`` too. Each row then carries its total beside it for the
    window that ranks it and for its cursor; here, on SQLite and PostgreSQL."""

    alice = await member(api_database, "alice")
    lab = await _homelab(alice)
    hulk = lab["hulk"]["id"]
    parts = {
        item["name"]: item
        for item in (await alice.ok("GET", f"/api/things?parent_id={hulk}&{KEPT}"))["items"]
    }
    for name, price in (("SSD", "120"), ("CPU", "300"), ("RAM", "80")):
        await alice.ok(
            "PATCH", f"/api/things/{parts[name]['id']}", {"price": price, "currency": "EUR"}
        )
    # Inside the RAM, a heatsink: the RAM adds up to 80 + 500, the dearest in
    # total though the cheapest itself, and last by name and by when it came.
    sink = await alice.thing("Heatsink", parent_id=parts["RAM"]["id"])
    await alice.ok("PATCH", f"/api/things/{sink['id']}", {"price": "500", "currency": "EUR"})

    for q in ("sort:total(price):desc", "total(price)>=200 sort:total(price):desc"):
        batch = await alice.ok(
            "GET", _children(hulk, lab["nas"]["id"], extra=f"{KEPT}&limit=1&q={q}")
        )
        page = batch["parents"][0]
        single = await alice.ok("GET", f"/api/things?parent_id={hulk}&{KEPT}&limit=1&q={q}")
        # The parent's first page is its single list's, in the totals' order.
        assert page["items"] == single["items"]
        assert (_names(page), page["total"], page["has_more"]) == (
            ["RAM"],
            single["total"],
            True,
        )
        # Its cursor goes on in that list, with nothing seen twice or missed,
        # and ends: three pages at most, so a cursor that never ends fails here
        # rather than running the suite into its time limit.
        seen = _names(page)
        cursor = page["next_cursor"]
        for _ in range(3):
            if not cursor:
                break
            rest = await alice.ok(
                "GET", f"/api/things?parent_id={hulk}&{KEPT}&limit=1&q={q}&cursor={cursor}"
            )
            seen += _names(rest)
            cursor = rest["next_cursor"] if rest["has_more"] else None
        assert cursor is None, f"the cursor goes on past {seen}"
        assert seen == (["RAM", "CPU", "SSD"] if q.startswith("sort:") else ["RAM", "CPU"])
