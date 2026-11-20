"""A delete a person confirmed on a count: a Thing with what it holds
(``children=delete_subtree``) and a class taken off the Things that carry it
(``detach=true``). With the count the confirm showed, a different one now is
a 409 and nothing is deleted; without it, the delete goes as before.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database."""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _names(owner) -> list[str]:
    return sorted(item["name"] for item in (await owner.ok("GET", "/api/things"))["items"])


async def test_a_subtree_that_grew_since_its_count_is_not_deleted(api_database) -> None:
    alice = await member(api_database, "subtree")
    box = await alice.thing("Box", is_place=True)
    await alice.thing("Cable", parent_id=box["id"])
    await alice.thing("Adapter", parent_id=box["id"])
    counted = (await alice.ok("GET", f"/api/things/{box['id']}"))["descendants_count"]
    assert counted == 2
    # Moved in meanwhile, by another member or another tab.
    await alice.thing("Passport", parent_id=box["id"])

    status, body, _ = await alice.call(
        "DELETE",
        f"/api/things/{box['id']}",
        children="delete_subtree",
        expected_descendants=counted,
    )

    assert status == 409 and body["detail"]["code"] == "thing.subtree_changed"
    assert body["detail"]["params"]["descendants_count"] == 3
    assert await _names(alice) == ["Adapter", "Box", "Cable", "Passport"]
    gone = await alice.ok(
        "DELETE", f"/api/things/{box['id']}", children="delete_subtree", expected_descendants=3
    )
    assert gone["deleted_descendants"] == 3
    assert await _names(alice) == []


async def test_a_class_carried_by_more_things_since_its_count_is_not_deleted(
    api_database,
) -> None:
    alice = await member(api_database, "detach")
    lens = await alice.ok("POST", "/api/classes", {"name": "Lens", "fields": []})
    await alice.thing("50mm", class_ids=[lens["id"]])
    counted = (await alice.ok("GET", f"/api/classes/{lens['id']}"))["things_count"]
    assert counted == 1
    await alice.thing("85mm", class_ids=[lens["id"]])

    status, body, _ = await alice.call(
        "DELETE", f"/api/classes/{lens['id']}", detach="true", expected_things=counted
    )

    assert status == 409 and body["detail"]["code"] == "class.use_changed"
    assert body["detail"]["params"]["things_count"] == 2
    assert (await alice.ok("GET", f"/api/classes/{lens['id']}"))["things_count"] == 2
    gone = await alice.ok("DELETE", f"/api/classes/{lens['id']}", detach="true", expected_things=2)
    assert gone["detached_things"] == 2


async def test_without_a_count_the_deletes_go_as_before(api_database) -> None:
    alice = await member(api_database, "uncounted")
    box = await alice.thing("Box", is_place=True)
    await alice.thing("Cable", parent_id=box["id"])
    lens = await alice.ok("POST", "/api/classes", {"name": "Lens", "fields": []})
    await alice.thing("50mm", class_ids=[lens["id"]])

    await alice.ok("DELETE", f"/api/things/{box['id']}", children="delete_subtree")
    await alice.ok("DELETE", f"/api/classes/{lens['id']}", detach="true")

    assert await _names(alice) == ["50mm"]
