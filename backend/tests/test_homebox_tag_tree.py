"""A Homebox import keeps its tag tree: each tag sits under the one Homebox
put it under (``tag_children``), with the kit's icon that draws Homebox's and
the nearest of the app's colours. A tag already set up here keeps what it has;
only what it lacks is filled in. A tag no imported Thing carries and none
sits under stays out.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
PostgreSQL."""

from __future__ import annotations

import pytest

from app.application.imports.homebox_tags import tag_color
from tests.homebox_support import entity, homebox_zip, new_id
from tests.test_imports_api import _import, _upload, storage  # noqa: F401  (fixture)
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _export() -> bytes:
    electronics = {"id": new_id(), "name": "Electronics", "color": "#3b82f6", "icon": "laptop"}
    cables = {
        "id": new_id(),
        "name": "Cables",
        "color": "#22c55e",
        "icon": "power-plug-outline",
        "tag_children": electronics["id"],
    }
    usb = {"id": new_id(), "name": "USB", "color": "", "icon": "dumbbell"}
    usb["tag_children"] = cables["id"]
    unused = {"id": new_id(), "name": "Unused", "color": "#ff0000", "icon": ""}
    usb_cable, hdmi, rake = entity("USB-C cable"), entity("HDMI cable"), entity("Rake")
    return homebox_zip(
        [usb_cable, hdmi, rake],
        tags=[usb, cables, unused, electronics],
        tag_entities=[
            {"entity_id": usb_cable["id"], "tag_id": usb["id"]},
            {"entity_id": hdmi["id"], "tag_id": cables["id"]},
        ],
    )


def _shape(tags: list[dict]) -> dict[str, tuple]:
    names = {tag["id"]: tag["name"] for tag in tags}
    return {tag["name"]: (names.get(tag["parent_id"]), tag["icon"], tag["color"]) for tag in tags}


async def test_a_homebox_import_keeps_where_each_tag_sits_and_how_it_looks(
    api_database,
    storage,  # noqa: F811
) -> None:
    alice = await member(api_database, "alice")
    data = _export()

    status, preview = await _upload(alice, data)
    assert status == 201, preview
    # Electronics comes too: the tags the Things carry sit under it.
    assert preview["preview"]["counts"]["tags"] == 3
    assert preview["preview"]["new_tags"] == 3
    warnings = {warning["code"]: warning["count"] for warning in preview["preview"]["warnings"]}
    assert warnings["tag_icons_left_out"] == 1
    await alice.ok("DELETE", f"/api/imports/{preview['id']}")

    done = await _import(api_database, alice, data)
    assert done["status"] == "done", done
    assert done["result"]["tags_created"] == 3

    assert _shape(await alice.ok("GET", "/api/things/tags")) == {
        "Electronics": (None, "laptop", "blue"),
        "Cables": ("Electronics", "power", "green"),
        # Homebox's dumbbell has no match here.
        "USB": ("Cables", None, None),
    }
    found = await alice.ok("GET", "/api/things", tag="Electronics")
    assert sorted(item["name"] for item in found["items"]) == ["HDMI cable", "USB-C cable"]


async def test_a_tag_set_up_here_keeps_what_it_has_and_gets_what_it_lacks(
    api_database,
    storage,  # noqa: F811
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Patch cord", tags=["cables"])
    cables = (await alice.ok("GET", "/api/things/tags"))[0]
    await alice.ok("PATCH", f"/api/things/tags/{cables['id']}", {"color": "red"})

    done = await _import(api_database, alice, _export())
    assert done["status"] == "done", done
    assert done["result"]["tags_created"] == 2
    shape = _shape(await alice.ok("GET", "/api/things/tags"))
    # Its name, its colour; the parent and icon it had none of come from Homebox.
    assert shape["cables"] == ("Electronics", "power", "red")

    # The same export again changes nothing.
    again = await _import(api_database, alice, _export())
    assert again["result"]["tags_created"] == 0
    assert _shape(await alice.ok("GET", "/api/things/tags")) == shape


def test_a_homebox_colour_becomes_the_nearest_named_colour() -> None:
    assert [
        tag_color(value)
        for value in ("#ef4444", "#F97316", "#eab308", "#22c55e", "#14b8a6", "#3b82f6")
    ] == ["red", "orange", "yellow", "green", "teal", "blue"]
    assert [tag_color(value) for value in ("#a855f7", "#ec4899", "#888", "#000000", "fff")] == [
        "purple",
        "pink",
        "grey",
        "grey",
        "grey",
    ]
    assert [tag_color(value) for value in ("", None, "blue", "#12345")] == [None] * 4
