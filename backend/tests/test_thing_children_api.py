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
