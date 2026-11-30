"""Nested tags: a tag may sit under another of its workspace (five levels at
most, never under itself or a tag below it) and have an icon and a colour.
Filtering by a tag finds the Things of every tag below it too, wherever a
tag filters (``?tag=``, ``tag:``, a list's tag, Maintenance's tag).

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
PostgreSQL."""

from __future__ import annotations

from itertools import pairwise

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _by_name(tags: list[dict]) -> dict[str, dict]:
    return {tag["name"]: tag for tag in tags}


async def _tagged(alice) -> dict[str, dict]:
    """Electronics > Cables > USB, and Garden beside them; one Thing on each
    of the lower two and one untagged."""

    await alice.thing("USB-C cable", tags=["USB"])
    await alice.thing("HDMI cable", tags=["Cables"])
    await alice.thing("Rake", tags=["Garden"])
    await alice.thing("Chair")
    created = {}
    for name in ("Electronics", "Cables", "USB", "Garden"):
        created[name] = await alice.ok("POST", "/api/things/tags", {"name": name})
    await alice.ok(
        "PATCH",
        f"/api/things/tags/{created['Cables']['id']}",
        {"parent_id": created["Electronics"]["id"]},
    )
    await alice.ok(
        "PATCH", f"/api/things/tags/{created['USB']['id']}", {"parent_id": created["Cables"]["id"]}
    )
    return created


async def _names(alice, **query) -> list[str]:
    page = await alice.ok("GET", "/api/things", **query)
    return sorted(item["name"] for item in page["items"])


async def test_a_tag_sits_under_another_and_is_listed_for_the_tags_below_it(api_database) -> None:
    alice = await member(api_database, "alice")
    created = await _tagged(alice)

    tags = _by_name(await alice.ok("GET", "/api/things/tags"))
    # No Thing carries Electronics itself: it is listed for the tags under it.
    assert sorted(tags) == ["Cables", "Electronics", "Garden", "USB"]
    assert tags["Electronics"]["things_count"] == 0
    assert tags["Electronics"]["parent_id"] is None
    assert tags["Cables"]["parent_id"] == created["Electronics"]["id"]
    assert tags["USB"]["parent_id"] == created["Cables"]["id"]
    # Without an icon or a colour a tag says none, as every tag did before.
    assert (tags["Garden"]["icon"], tags["Garden"]["color"]) == (None, None)

    # Back to the top: Electronics carries nothing and nothing sits under it,
    # and is listed still: a tag stays until it is deleted.
    await alice.ok("PATCH", f"/api/things/tags/{created['Cables']['id']}", {"parent_id": None})
    tags = _by_name(await alice.ok("GET", "/api/things/tags"))
    assert tags["Electronics"]["things_count"] == 0
    assert tags["Cables"]["parent_id"] is None


async def test_filtering_by_a_tag_finds_the_things_of_the_tags_below_it(api_database) -> None:
    alice = await member(api_database, "alice")
    await _tagged(alice)

    assert await _names(alice, tag="electronics") == ["HDMI cable", "USB-C cable"]
    assert await _names(alice, tag="Cables") == ["HDMI cable", "USB-C cable"]
    # The lowest tag finds only its own.
    assert await _names(alice, tag="USB") == ["USB-C cable"]
    assert await _names(alice, q="tag:electronics") == ["HDMI cable", "USB-C cable"]
    assert await _names(alice, q="tag=Electronics") == ["HDMI cable", "USB-C cable"]
    assert await _names(alice, q="tag:garden|usb") == ["Rake", "USB-C cable"]
    assert await _names(alice, q="-tag:electronics") == ["Chair", "Rake"]
    # Two tag terms in one search each walk their own tree.
    assert await _names(alice, q="tag:electronics -tag:usb") == ["HDMI cable"]

    # A dynamic list's tag and Maintenance's tag filter read it the same way.
    the_list = await alice.ok(
        "POST", "/api/lists", {"name": "Electronics", "kind": "dynamic", "tag": "Electronics"}
    )
    assert await _names(alice, q='list:"Electronics"') == ["HDMI cable", "USB-C cable"]
    assert the_list["tag"] == "Electronics"
    usb = (await alice.ok("GET", "/api/things", tag="USB"))["items"][0]
    await alice.ok("POST", f"/api/things/{usb['id']}/maintenance", {"title": "Check"})
    upcoming = await alice.ok("GET", "/api/maintenance", tag="electronics")
    assert [entry["title"] for entry in upcoming["items"]] == ["Check"]


async def test_a_tag_has_an_icon_and_a_colour_until_they_are_cleared(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Rake", tags=["Garden"])
    garden = _by_name(await alice.ok("GET", "/api/things/tags"))["Garden"]

    changed = await alice.ok(
        "PATCH", f"/api/things/tags/{garden['id']}", {"icon": "tools", "color": "green"}
    )
    assert (changed["icon"], changed["color"], changed["things_count"]) == ("tools", "green", 1)
    # A key left out stays; one emoji is an icon too.
    changed = await alice.ok("PATCH", f"/api/things/tags/{garden['id']}", {"icon": "🌱"})
    assert (changed["icon"], changed["color"]) == ("🌱", "green")
    listed = _by_name(await alice.ok("GET", "/api/things/tags"))["Garden"]
    assert (listed["icon"], listed["color"]) == ("🌱", "green")

    cleared = await alice.ok("PATCH", f"/api/things/tags/{garden['id']}", {"color": None})
    assert (cleared["icon"], cleared["color"]) == ("🌱", None)

    for wrong in ({"color": "chartreuse"}, {"icon": "two words"}, {"icon": "🌱🌱"}):
        status, body, _ = await alice.call("PATCH", f"/api/things/tags/{garden['id']}", wrong)
        assert status == 422, (wrong, body)


async def test_creating_a_tag_finds_the_one_of_that_name_whatever_its_case(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Drill", tags=["Tools"])
    tools = _by_name(await alice.ok("GET", "/api/things/tags"))["Tools"]

    workshop = await alice.ok("POST", "/api/things/tags", {"name": "Workshop", "color": "orange"})
    again = await alice.ok(
        "POST", "/api/things/tags", {"name": "tools", "parent_id": workshop["id"]}
    )
    assert again["id"] == tools["id"]
    assert (again["name"], again["parent_id"], again["things_count"]) == (
        "Tools",
        workshop["id"],
        1,
    )
    listed = _by_name(await alice.ok("GET", "/api/things/tags"))
    assert listed["Workshop"]["color"] == "orange"
    # A Thing saved with the tag keeps where it sits.
    await alice.thing("Saw", tags=["TOOLS"])
    assert (
        _by_name(await alice.ok("GET", "/api/things/tags"))["Tools"]["parent_id"]
        == (workshop["id"])
    )


async def test_a_tag_never_goes_under_itself_or_a_tag_below_it(api_database) -> None:
    alice = await member(api_database, "alice")
    created = await _tagged(alice)
    electronics, usb = created["Electronics"]["id"], created["USB"]["id"]

    for parent in (electronics, usb):
        status, body, _ = await alice.call(
            "PATCH", f"/api/things/tags/{electronics}", {"parent_id": parent}
        )
        assert status == 409, body
        assert body["detail"]["code"] == "tag.cycle"
    assert _by_name(await alice.ok("GET", "/api/things/tags"))["Electronics"]["parent_id"] is None


async def test_tags_go_five_levels_deep_at_most(api_database) -> None:
    alice = await member(api_database, "alice")
    levels = []
    for depth in range(1, 7):
        tag = await alice.ok("POST", "/api/things/tags", {"name": f"Level {depth}"})
        levels.append(tag)
    for upper, lower in pairwise(levels[:5]):
        await alice.ok("PATCH", f"/api/things/tags/{lower['id']}", {"parent_id": upper["id"]})

    # A sixth level under the fifth.
    status, body, _ = await alice.call(
        "PATCH", f"/api/things/tags/{levels[5]['id']}", {"parent_id": levels[4]["id"]}
    )
    assert status == 409, body
    assert body["detail"]["code"] == "tag.too_deep"
    assert body["detail"]["params"] == {"most": 5}
    # Nor a tree of two levels under the fifth or fourth: its lower tag would be
    # the seventh or sixth; under the third it is the fifth.
    await alice.ok("PATCH", f"/api/things/tags/{levels[5]['id']}", {"parent_id": None})
    pair = await alice.ok("POST", "/api/things/tags", {"name": "Pair"})
    await alice.ok("PATCH", f"/api/things/tags/{levels[5]['id']}", {"parent_id": pair["id"]})
    status, body, _ = await alice.call(
        "PATCH", f"/api/things/tags/{pair['id']}", {"parent_id": levels[4]["id"]}
    )
    assert (status, body["detail"]["code"]) == (409, "tag.too_deep")
    status, body, _ = await alice.call(
        "PATCH", f"/api/things/tags/{pair['id']}", {"parent_id": levels[3]["id"]}
    )
    assert (status, body["detail"]["code"]) == (409, "tag.too_deep")
    await alice.ok("PATCH", f"/api/things/tags/{pair['id']}", {"parent_id": levels[2]["id"]})
    # Made under a parent at once, the same rule.
    status, body, _ = await alice.call(
        "POST", "/api/things/tags", {"name": "Too deep", "parent_id": levels[4]["id"]}
    )
    assert (status, body["detail"]["code"]) == (409, "tag.too_deep")


async def test_another_workspaces_tag_answers_like_one_that_never_existed(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.thing("Rake", tags=["Garden"])
    await bob.thing("Hose", tags=["Outdoor"])
    garden = _by_name(await alice.ok("GET", "/api/things/tags"))["Garden"]
    outdoor = _by_name(await bob.ok("GET", "/api/things/tags"))["Outdoor"]

    status, body, _ = await bob.call("PATCH", f"/api/things/tags/{garden['id']}", {"color": "red"})
    assert (status, body["detail"]["code"]) == (404, "tag.not_found")
    status, body, _ = await alice.call(
        "PATCH", f"/api/things/tags/{garden['id']}", {"parent_id": outdoor["id"]}
    )
    assert (status, body["detail"]["code"]) == (404, "tag.parent_not_found")
    assert _by_name(await alice.ok("GET", "/api/things/tags"))["Garden"]["color"] is None
