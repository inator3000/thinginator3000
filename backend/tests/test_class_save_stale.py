"""A class saved over one that changed after the editor read it.

``PUT`` replaces the whole class: a field the request leaves out is deleted
with every value Things hold in it. An editor opened before another tab or
member added a field would send the fields without it, so a save carries the
``updated_at`` it read and one that is no longer the class's is a 409. Every
test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its own
PostgreSQL database (the release gate's PostgreSQL leg).
"""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, things_by_name
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _values(thing: dict, class_id: str) -> dict[str, str | None]:
    block = next(item for item in thing["applied_classes"] if item["id"] == class_id)
    return {field["name"]: field["value"] for field in block["fields"]}


def _code(body: dict) -> str | None:
    detail = body.get("detail")
    return detail.get("code") if isinstance(detail, dict) else None


async def test_a_stale_class_save_is_refused_and_keeps_a_field_added_meanwhile(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "CPU", "type": "text"}]}
    )
    # One tab opens the editor.
    read = await alice.ok("GET", f"/api/classes/{cls['id']}")
    cpu = {"id": read["fields"][0]["id"], "name": "CPU", "type": "text"}
    # Another adds a field, and a Thing fills it.
    fresh = await alice.ok(
        "PUT",
        f"/api/classes/{cls['id']}",
        {
            "name": "Server",
            "fields": [cpu, {"name": "Serial of board", "type": "text"}],
            "updated_at": read["updated_at"],
        },
    )
    board = fresh["fields"][1]["id"]
    thing = await alice.thing(
        "eva-01", class_ids=[cls["id"]], field_values=[{"field_id": board, "value": "SN-42"}]
    )

    # The first tab saves its form: a rename, and the fields as it read them.
    status, body, _ = await alice.call(
        "PUT",
        f"/api/classes/{cls['id']}",
        {"name": "Server (rack)", "fields": [cpu], "updated_at": read["updated_at"]},
    )

    after = await alice.ok("GET", f"/api/things/{thing['id']}")
    assert (status, _values(after, cls["id"])) == (409, {"CPU": None, "Serial of board": "SN-42"})
    assert _code(body) == "class.stale"
    now = await alice.ok("GET", f"/api/classes/{cls['id']}")
    assert now["name"] == "Server"
    assert [(f["name"], f["values_count"]) for f in now["fields"]] == [
        ("CPU", 0),
        ("Serial of board", 1),
    ]

    # Read again, the same form saves, and deleting the field is then a choice.
    saved = await alice.ok(
        "PUT",
        f"/api/classes/{cls['id']}",
        {"name": "Server (rack)", "fields": [cpu], "updated_at": now["updated_at"]},
    )
    assert saved["name"] == "Server (rack)" and saved["updated_at"] != now["updated_at"]
    assert [f["name"] for f in saved["fields"]] == ["CPU"]


async def test_each_save_moves_the_class_on(api_database) -> None:
    alice = await member(api_database, "alice")
    cls = await alice.ok("POST", "/api/classes", {"name": "Phone"})
    first = await alice.ok(
        "PUT",
        f"/api/classes/{cls['id']}",
        {"name": "Phone", "description": "Pocket", "updated_at": cls["updated_at"]},
    )
    # The answer is what the next save sends.
    second = await alice.ok(
        "PUT",
        f"/api/classes/{cls['id']}",
        {"name": "Phones", "updated_at": first["updated_at"]},
    )
    assert second["name"] == "Phones" and second["description"] is None
    # The same save sent twice: the second is from a class that is gone.
    status, body, _ = await alice.call(
        "PUT",
        f"/api/classes/{cls['id']}",
        {"name": "Phones", "updated_at": first["updated_at"]},
    )
    assert (status, _code(body)) == (409, "class.stale")
    status, body, _ = await alice.call("PUT", f"/api/classes/{cls['id']}", {"name": "Phones"})
    assert status == 422


async def _details(alice) -> dict:
    items = (await alice.ok("GET", "/api/classes/builtin"))["items"]
    return next(item for item in items if item["key"] == "details")


def _builtin_values(thing: dict) -> dict[str, str | None]:
    return {field["name"]: field["value"] for field in thing["builtin_fields"]["details"]}


async def test_a_stale_built_in_class_save_is_refused_and_keeps_a_field_added_meanwhile(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    never = await _details(alice)
    # A workspace that never changed the block: its editor reads null.
    assert never["updated_at"] is None
    first = await alice.ok(
        "PUT",
        "/api/classes/builtin/details",
        {"fields": [{"name": "Firmware", "type": "text"}], "updated_at": None},
    )
    firmware = {"id": first["custom_fields"][0]["id"], "name": "Firmware", "type": "text"}
    # A second first save, from an editor that read the block before that one.
    status, body, _ = await alice.call(
        "PUT", "/api/classes/builtin/details", {"fields": [], "updated_at": None}
    )
    assert (status, _code(body)) == (409, "class.stale")

    read = await _details(alice)
    fresh = await alice.ok(
        "PUT",
        "/api/classes/builtin/details",
        {
            "fields": [firmware, {"name": "BIOS", "type": "text"}],
            "updated_at": read["updated_at"],
        },
    )
    bios = fresh["custom_fields"][1]["id"]
    thing = await alice.thing("board", field_values=[{"field_id": bios, "value": "F21"}])

    status, body, _ = await alice.call(
        "PUT",
        "/api/classes/builtin/details",
        {"hidden_fields": ["model"], "fields": [firmware], "updated_at": read["updated_at"]},
    )

    after = await alice.ok("GET", f"/api/things/{thing['id']}")
    assert (status, _builtin_values(after)) == (409, {"Firmware": None, "BIOS": "F21"})
    assert _code(body) == "class.stale"
    now = await _details(alice)
    assert [f["key"] for f in now["fields"] if f["hidden"]] == []
    saved = await alice.ok(
        "PUT",
        "/api/classes/builtin/details",
        {"hidden_fields": ["model"], "fields": [firmware], "updated_at": now["updated_at"]},
    )
    assert [f["name"] for f in saved["custom_fields"]] == ["Firmware"]
    assert saved["updated_at"] != now["updated_at"]


async def test_an_import_that_adds_a_built_in_field_makes_an_open_editor_stale(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    fields = await alice.ok(
        "PUT",
        "/api/classes/builtin/details",
        {"fields": [{"name": "Firmware", "type": "text"}], "updated_at": None},
    )
    await alice.thing(
        "board", field_values=[{"field_id": fields["custom_fields"][0]["id"], "value": "F21"}]
    )
    await bob.ok(
        "PUT",
        "/api/classes/builtin/details",
        {"fields": [{"name": "Location code", "type": "text"}], "updated_at": None},
    )
    # Bob's editor is open while his import adds Alice's field to the block.
    read = await _details(bob)
    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    status, body, _ = await bob.call(
        "PUT",
        "/api/classes/builtin/details",
        {
            "fields": [{k: read["custom_fields"][0][k] for k in ("id", "name", "type")}],
            "updated_at": read["updated_at"],
        },
    )

    board = (await things_by_name(bob))["board"]
    assert (status, _builtin_values(board)) == (409, {"Location code": None, "Firmware": "F21"})
    assert _code(body) == "class.stale"
