"""Deleting a tag (Tags → ⋯ → Delete): it is taken off every Thing that has
it, each with the History entry a bulk edit's tag removal writes, and then it
is gone; the tags under it move up to the tag it sat under. A tag made on its
own (Tags → New tag) is listed before any Thing has it.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
PostgreSQL."""

from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import select

from db.models import ThingEvent
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _by_name(tags: list[dict]) -> dict[str, dict]:
    return {tag["name"]: tag for tag in tags}


async def _history(api_database, thing_id: str) -> list[tuple[str, dict]]:
    async with api_database.session_factory() as db:
        rows = await db.execute(
            select(ThingEvent.event_type, ThingEvent.payload)
            .where(ThingEvent.thing_id == UUID(thing_id))
            .order_by(ThingEvent.created_at, ThingEvent.id)
        )
        return [(kind, payload) for kind, payload in rows]


async def _names(alice, **query) -> list[str]:
    page = await alice.ok("GET", "/api/things", **query)
    return sorted(item["name"] for item in page["items"])


async def test_deleting_a_tag_in_use_takes_it_off_its_things_then_deletes_it(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    rake = await alice.thing("Rake", tags=["Garden", "Tools"])
    hose = await alice.thing("Hose", tags=["Garden"])
    chair = await alice.thing("Chair", tags=["Tools"])
    garden = _by_name(await alice.ok("GET", "/api/things/tags"))["Garden"]
    assert garden["things_count"] == 2

    deleted = await alice.ok("DELETE", f"/api/things/tags/{garden['id']}")

    assert deleted == {"things_count": 2, "moved_up": 0}
    assert sorted(_by_name(await alice.ok("GET", "/api/things/tags"))) == ["Tools"]
    assert (await alice.ok("GET", f"/api/things/{rake['id']}"))["tags"] == ["Tools"]
    assert (await alice.ok("GET", f"/api/things/{hose['id']}"))["tags"] == []
    assert await _names(alice, tag="Garden") == []
    # Each Thing it was taken off says so in its History, as a bulk removal does.
    for thing in (rake, hose):
        kind, payload = (await _history(api_database, thing["id"]))[-1]
        assert kind == "updated"
        assert payload["fields"] == ["tags"]
        assert payload["tags"] == {"added": [], "removed": ["Garden"]}
    # A Thing without the tag is left alone.
    assert [kind for kind, _ in await _history(api_database, chair["id"])] == ["created"]


async def test_deleting_a_tag_moves_the_tags_under_it_up(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("USB-C cable", tags=["USB"])
    await alice.thing("HDMI cable", tags=["Cables"])
    created = {}
    for name in ("Electronics", "Cables", "USB"):
        created[name] = await alice.ok("POST", "/api/things/tags", {"name": name})
    await alice.ok(
        "PATCH",
        f"/api/things/tags/{created['Cables']['id']}",
        {"parent_id": created["Electronics"]["id"]},
    )
    await alice.ok(
        "PATCH", f"/api/things/tags/{created['USB']['id']}", {"parent_id": created["Cables"]["id"]}
    )

    deleted = await alice.ok("DELETE", f"/api/things/tags/{created['Cables']['id']}")

    assert deleted == {"things_count": 1, "moved_up": 1}
    tags = _by_name(await alice.ok("GET", "/api/things/tags"))
    assert sorted(tags) == ["Electronics", "USB"]
    assert tags["USB"]["parent_id"] == created["Electronics"]["id"]
    # Filtering by the tag above still finds the Things of the tag moved up.
    assert await _names(alice, tag="Electronics") == ["USB-C cable"]


async def test_a_tag_made_on_its_own_is_listed_until_it_is_deleted(api_database) -> None:
    alice = await member(api_database, "alice")
    made = await alice.ok("POST", "/api/things/tags", {"name": "Spares", "color": "teal"})

    listed = _by_name(await alice.ok("GET", "/api/things/tags"))
    assert listed["Spares"]["things_count"] == 0
    assert listed["Spares"]["color"] == "teal"

    assert await alice.ok("DELETE", f"/api/things/tags/{made['id']}") == {
        "things_count": 0,
        "moved_up": 0,
    }
    assert "Spares" not in _by_name(await alice.ok("GET", "/api/things/tags"))
    status, body, _ = await alice.call("DELETE", f"/api/things/tags/{made['id']}")
    assert (status, body["detail"]["code"]) == (404, "tag.not_found")


async def test_another_workspaces_tag_is_not_deleted(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    rake = await alice.thing("Rake", tags=["Garden"])
    garden = _by_name(await alice.ok("GET", "/api/things/tags"))["Garden"]

    status, body, _ = await bob.call("DELETE", f"/api/things/tags/{garden['id']}")

    assert (status, body["detail"]["code"]) == (404, "tag.not_found")
    assert (await alice.ok("GET", f"/api/things/{rake['id']}"))["tags"] == ["Garden"]


async def test_a_delete_of_a_tag_more_things_have_now_deletes_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    rake = await alice.thing("Rake", tags=["Garden"])
    garden = _by_name(await alice.ok("GET", "/api/things/tags"))["Garden"]
    # The confirm said 1 thing; another got the tag before it was answered.
    await alice.thing("Hose", tags=["Garden"])

    status, body, _ = await alice.call(
        "DELETE", f"/api/things/tags/{garden['id']}", expected_things=garden["things_count"]
    )

    assert (status, body["detail"]["code"]) == (409, "tag.things_changed")
    assert body["detail"]["params"] == {"things_count": 2}
    assert (await alice.ok("GET", f"/api/things/{rake['id']}"))["tags"] == ["Garden"]
    assert [kind for kind, _ in await _history(api_database, rake["id"])] == ["created"]
    # Asked again with the number now, it goes.
    deleted = await alice.ok("DELETE", f"/api/things/tags/{garden['id']}", expected_things=2)
    assert deleted["things_count"] == 2


async def test_new_tag_refuses_a_name_a_tag_has_and_leaves_that_tag_alone(api_database) -> None:
    alice = await member(api_database, "alice")
    street = await alice.ok("POST", "/api/things/tags", {"name": "Straße", "color": "teal"})

    # The same name as the server compares names (casefold): ß is ss.
    status, body, _ = await alice.call(
        "POST",
        "/api/things/tags",
        {"name": "STRASSE", "color": "red", "icon": "box", "create_only": True},
    )

    assert (status, body["detail"]["code"]) == (409, "tag.name_taken")
    assert body["detail"]["params"] == {"name": "Straße"}
    kept = _by_name(await alice.ok("GET", "/api/things/tags"))["Straße"]
    assert (kept["id"], kept["color"], kept["icon"]) == (street["id"], "teal", None)
    made = await alice.ok(
        "POST", "/api/things/tags", {"name": "Spares", "color": "red", "create_only": True}
    )
    assert (made["name"], made["color"], made["things_count"]) == ("Spares", "red", 0)
