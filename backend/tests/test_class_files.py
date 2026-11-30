"""Classes → Export and Import: class definitions as a file.

A file holds the classes' schema only, by key, never an id, a Thing or a
value. Imported into an empty workspace it makes the same classes; a class
whose key the workspace has is replaced, kept beside it or skipped as the
person says; a file of another version, or one whose references leave the
file, is refused whole. Every test runs on a SQLite file and, with
``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL database.
"""

from __future__ import annotations

import json
import re

import pytest

from app.contracts.class_files import CLASS_FILE_MAX_CLASSES
from tests.things_support import member

pytestmark = pytest.mark.asyncio

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)


def _code(body: dict) -> str | None:
    detail = body.get("detail")
    return detail.get("code") if isinstance(detail, dict) else None


async def _workspace_classes(owner) -> list[dict]:
    """The classes as the Classes page shows them, without ids or counts."""

    items = (await owner.ok("GET", "/api/classes"))["items"]
    return [
        {
            "name": cls["name"],
            "description": cls["description"],
            "fields": [
                {
                    "name": item["name"],
                    "type": item["type"],
                    "unit": item["unit"],
                    "required": item["required"],
                    "min": item["min"],
                    "max": item["max"],
                    "accepts": [ref["name"] for ref in item["accepts_classes"]],
                    "default": item["default"],
                    "follows": item["follows"]["name"] if item["follows"] else None,
                }
                for item in cls["fields"]
            ],
        }
        for cls in items
    ]


async def _catalog(owner) -> dict:
    """Memory module, Phone and Server: a slot accepting a class, fields that
    follow a field of another class and a built-in field, defaults and units,
    and names and defaults YAML 1.1 reads as something else."""

    memory = await owner.ok(
        "POST",
        "/api/classes",
        {
            "name": "Memory module",
            "description": "DIMM or SO-DIMM",
            "fields": [
                {"name": "Size", "type": "number", "unit": "GB", "default": "8"},
                {"name": "Kind", "type": "text", "default": "no"},
            ],
        },
    )
    phone = await owner.ok(
        "POST",
        "/api/classes",
        {"name": "Phone", "fields": [{"name": "Price", "type": "number", "unit": "€"}]},
    )
    price = phone["fields"][0]["id"]
    server = await owner.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "CPU", "type": "text", "required": True, "default": "1.10"},
                {
                    "name": "RAM",
                    "type": "item",
                    "min": 1,
                    "max": 4,
                    "accepts_class_ids": [memory["id"]],
                },
                {"name": "on", "type": "text", "default": "off"},
                {"name": "Paid", "type": "number", "follows": {"column": "price"}},
                {"name": "Phone price", "type": "number", "follows": {"field_id": price}},
                {"name": "Manual", "type": "url", "default": "https://example.com/m"},
            ],
        },
    )
    return {"memory": memory, "phone": phone, "server": server}


async def test_an_export_imported_into_an_empty_workspace_makes_the_same_classes(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export")

    assert (file["kind"], file["version"]) == ("classes", 1)
    assert [cls["key"] for cls in file["classes"]] == ["memory_module", "phone", "server"]
    server = file["classes"][2]
    assert server["fields"][1] == {
        "key": "ram",
        "name": "RAM",
        "type": "item",
        "min": 1,
        "max": 4,
        "accepts": ["memory_module"],
    }
    assert [item.get("follows") for item in server["fields"]][3:5] == [
        "purchase.price",
        "phone.price",
    ]

    bob = await member(api_database, "bob")
    preview = await bob.ok("POST", "/api/classes/import/preview", {"file": file})
    assert [item["name"] for item in preview["create"]] == ["Memory module", "Phone", "Server"]
    assert preview["conflicts"] == []
    done = await bob.ok("POST", "/api/classes/import", {"file": file})
    assert [item["name"] for item in done["created"]] == ["Memory module", "Phone", "Server"]

    assert await _workspace_classes(bob) == await _workspace_classes(alice)
    assert await bob.ok("GET", "/api/classes/export") == file


async def test_yaml_words_and_numbers_written_as_text_stay_text(api_database) -> None:
    """``no``, ``on``, ``off`` and ``1.10`` are text in the file and come back as
    written; a number field's default may be written as a number."""

    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export")
    server = next(cls for cls in file["classes"] if cls["key"] == "server")
    assert [(f["name"], f.get("default")) for f in server["fields"][:3]] == [
        ("CPU", "1.10"),
        ("RAM", None),
        ("on", "off"),
    ]
    memory = file["classes"][0]
    memory["fields"][0]["default"] = 16

    bob = await member(api_database, "bob")
    await bob.ok("POST", "/api/classes/import", {"file": file})
    classes = {cls["name"]: cls for cls in await _workspace_classes(bob)}
    assert [(f["name"], f["default"]) for f in classes["Server"]["fields"][:3]] == [
        ("CPU", "1.10"),
        ("RAM", None),
        ("on", "off"),
    ]
    assert [(f["name"], f["default"]) for f in classes["Memory module"]["fields"]] == [
        ("Size", "16"),
        ("Kind", "no"),
    ]


async def test_an_export_names_no_id_and_reads_no_other_workspace(api_database) -> None:
    alice = await member(api_database, "alice")
    mine = await _catalog(alice)
    bob = await member(api_database, "bob")
    theirs = await bob.ok("POST", "/api/classes", {"name": "Secret", "fields": []})

    file = await alice.ok("GET", "/api/classes/export")
    assert UUID.search(json.dumps(file)) is None
    assert "Secret" not in json.dumps(file)

    # Another workspace's class answers as one that does not exist.
    status, body, _ = await alice.call("GET", "/api/classes/export", class_id=theirs["id"])
    assert (status, _code(body)) == (404, "class.not_found")

    # An id written into a file is no part of the format.
    server = next(cls for cls in file["classes"] if cls["key"] == "server")
    server["fields"][0]["id"] = mine["server"]["fields"][0]["id"]
    status, _body, _ = await bob.call("POST", "/api/classes/import", {"file": file})
    assert status == 422
    assert [cls["name"] for cls in await _workspace_classes(bob)] == ["Secret"]

    # Bob's import makes Bob's classes; Alice's stay hers.
    del server["fields"][0]["id"]
    await bob.ok("POST", "/api/classes/import", {"file": file})
    assert [cls["name"] for cls in await _workspace_classes(alice)] == [
        "Memory module",
        "Phone",
        "Server",
    ]
    bob_server = next(
        cls for cls in (await bob.ok("GET", "/api/classes"))["items"] if cls["name"] == "Server"
    )
    alice_ids = {item["id"] for cls in mine.values() for item in cls["fields"]}
    assert not {item["id"] for item in bob_server["fields"]} & alice_ids
    phone_price = bob_server["fields"][4]["follows"]
    assert phone_price["field_id"] not in alice_ids


async def test_exporting_chosen_classes_brings_the_classes_they_refer_to(api_database) -> None:
    alice = await member(api_database, "alice")
    made = await _catalog(alice)
    await alice.ok("POST", "/api/classes", {"name": "Lamp", "fields": []})

    file = await alice.ok("GET", "/api/classes/export", class_id=made["server"]["id"])
    assert [cls["key"] for cls in file["classes"]] == ["memory_module", "phone", "server"]
    one = await alice.ok("GET", "/api/classes/export", class_id=made["phone"]["id"])
    assert [cls["key"] for cls in one["classes"]] == ["phone"]


async def test_a_reference_outside_the_file_is_refused_and_nothing_is_saved(api_database) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export")
    file["classes"] = [cls for cls in file["classes"] if cls["key"] != "phone"]

    bob = await member(api_database, "bob")
    for path in ("/api/classes/import/preview", "/api/classes/import"):
        status, body, _ = await bob.call("POST", path, {"file": file})
        assert (status, _code(body)) == (422, "class.file_reference_outside"), body
        assert "phone.price" in body["detail"]["message"]
    assert await _workspace_classes(bob) == []

    # A slot's accepted class too.
    file = await alice.ok("GET", "/api/classes/export")
    file["classes"] = [cls for cls in file["classes"] if cls["key"] != "memory_module"]
    status, body, _ = await bob.call("POST", "/api/classes/import", {"file": file})
    assert (status, _code(body)) == (422, "class.file_reference_outside")
    assert await _workspace_classes(bob) == []


async def test_a_file_of_another_version_or_kind_is_refused_by_name(api_database) -> None:
    alice = await member(api_database, "alice")
    file = {"kind": "classes", "version": 6, "classes": [{"name": "Server", "shiny": True}]}
    status, body, _ = await alice.call("POST", "/api/classes/import/preview", {"file": file})
    assert status == 422
    assert "version 6" in json.dumps(body) and "versions 1, 2, 3, 4 and 5" in json.dumps(body)

    file = {"kind": "dashboard", "version": 1, "classes": []}
    status, body, _ = await alice.call("POST", "/api/classes/import", {"file": file})
    assert status == 422 and "not a classes file" in json.dumps(body)
    assert await _workspace_classes(alice) == []


async def _with_server(owner) -> tuple[dict, dict]:
    """A workspace's own Server: CPU and Old, a Thing with a value in each."""

    server = await owner.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [{"name": "CPU", "type": "text"}, {"name": "Old", "type": "text"}],
        },
    )
    cpu, old = (item["id"] for item in server["fields"])
    thing = await owner.thing(
        "eva-01",
        class_ids=[server["id"]],
        field_values=[{"field_id": cpu, "value": "EPYC"}, {"field_id": old, "value": "x"}],
    )
    return server, thing


def _file(*classes: dict) -> dict:
    return {"kind": "classes", "version": 1, "classes": list(classes)}


async def _resolved(owner, file: dict, choice: str) -> dict:
    """An import of ``file`` with ``choice`` for each conflict its preview shows,
    each with the class's ``updated_at`` as the preview read it."""

    preview = await owner.ok("POST", "/api/classes/import/preview", {"file": file})
    return {
        "file": file,
        "resolutions": {
            item["key"]: {"choice": choice, "updated_at": item["updated_at"]}
            for item in preview["conflicts"]
        },
    }


SERVER = {
    "key": "server",
    "name": "Server",
    "description": "Rack",
    "fields": [{"name": "CPU", "type": "text"}, {"name": "Rack units", "type": "number"}],
}
WATCHER = {
    "name": "Watcher",
    "fields": [{"name": "Seen CPU", "type": "text", "follows": "server.cpu"}],
}


async def test_the_preview_names_each_conflict_and_what_its_choices_do(api_database) -> None:
    alice = await member(api_database, "alice")
    server, _thing = await _with_server(alice)

    preview = await alice.ok(
        "POST", "/api/classes/import/preview", {"file": _file(SERVER, WATCHER)}
    )
    assert [item["name"] for item in preview["create"]] == ["Watcher"]
    assert preview["conflicts"] == [
        {
            "key": "server",
            "name": "Server",
            "existing_id": server["id"],
            "existing_name": "Server",
            "things_count": 1,
            "keep_both_name": "Server 2",
            "replace_drops": ["Old"],
            "updated_at": server["updated_at"],
        }
    ]
    # Without a choice for it, nothing is imported.
    status, body, _ = await alice.call(
        "POST", "/api/classes/import", {"file": _file(SERVER, WATCHER)}
    )
    assert (status, _code(body)) == (409, "class.import_unresolved")
    assert [cls["name"] for cls in await _workspace_classes(alice)] == ["Server"]


async def test_replace_keeps_values_of_fields_it_keeps_and_records_what_it_drops(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    server, thing = await _with_server(alice)

    done = await alice.ok(
        "POST",
        "/api/classes/import",
        await _resolved(alice, _file(SERVER, WATCHER), "replace"),
    )
    assert ([i["name"] for i in done["created"]], [i["name"] for i in done["replaced"]]) == (
        ["Watcher"],
        ["Server"],
    )
    now = await alice.ok("GET", f"/api/classes/{server['id']}")
    assert (now["description"], [f["name"] for f in now["fields"]]) == (
        "Rack",
        ["CPU", "Rack units"],
    )
    after = await alice.ok("GET", f"/api/things/{thing['id']}")
    block = next(item for item in after["applied_classes"] if item["id"] == server["id"])
    assert {f["name"]: f["value"] for f in block["fields"]} == {"CPU": "EPYC", "Rack units": None}
    events = (await alice.ok("GET", f"/api/things/{thing['id']}/events"))["items"]
    dropped = [e["payload"] for e in events if e["event_type"] == "class_fields_removed"]
    assert [(item["dropped_values"], item["archived_values"]) for item in dropped] == [
        ([], ["Old"])
    ]
    # The watcher follows the replaced class's own field, values and all.
    watcher = next(
        cls for cls in (await alice.ok("GET", "/api/classes"))["items"] if cls["name"] == "Watcher"
    )
    assert watcher["fields"][0]["follows"]["field_id"] == now["fields"][0]["id"]


async def test_keep_both_adds_the_file_class_under_a_free_name(api_database) -> None:
    alice = await member(api_database, "alice")
    server, thing = await _with_server(alice)
    await alice.ok("POST", "/api/classes", {"name": "Server 2", "fields": []})

    done = await alice.ok(
        "POST",
        "/api/classes/import",
        await _resolved(alice, _file(SERVER, WATCHER), "keep_both"),
    )
    assert [i["name"] for i in done["created"]] == ["Server 3", "Watcher"]
    classes = {cls["name"]: cls for cls in (await alice.ok("GET", "/api/classes"))["items"]}
    assert [f["name"] for f in classes["Server"]["fields"]] == ["CPU", "Old"]
    assert [f["name"] for f in classes["Server 3"]["fields"]] == ["CPU", "Rack units"]
    # A reference in the file is to the file's class, now Server 3.
    assert classes["Watcher"]["fields"][0]["follows"]["name"] == "Server 3 → CPU"
    after = await alice.ok("GET", f"/api/things/{thing['id']}")
    block = next(item for item in after["applied_classes"] if item["id"] == server["id"])
    assert {f["name"]: f["value"] for f in block["fields"]} == {"CPU": "EPYC", "Old": "x"}


async def test_skip_leaves_the_workspace_class_and_the_file_refers_to_it(api_database) -> None:
    alice = await member(api_database, "alice")
    server, _thing = await _with_server(alice)

    done = await alice.ok(
        "POST",
        "/api/classes/import",
        await _resolved(alice, _file(SERVER, WATCHER), "skip"),
    )
    assert (done["skipped"], [i["name"] for i in done["created"]]) == (["Server"], ["Watcher"])
    now = await alice.ok("GET", f"/api/classes/{server['id']}")
    assert ([f["name"] for f in now["fields"]], now["updated_at"]) == (
        ["CPU", "Old"],
        server["updated_at"],
    )
    watcher = next(
        cls for cls in (await alice.ok("GET", "/api/classes"))["items"] if cls["name"] == "Watcher"
    )
    assert watcher["fields"][0]["follows"]["field_id"] == server["fields"][0]["id"]

    # A field the skipped class does not have cannot be followed.
    looker = {
        "name": "Looker",
        "fields": [{"name": "U", "type": "number", "follows": "server.rack_units"}],
    }
    status, body, _ = await alice.call(
        "POST",
        "/api/classes/import",
        await _resolved(alice, _file(SERVER, looker), "skip"),
    )
    assert (status, _code(body)) == (422, "class.file_reference_invalid")
    assert "Looker" not in [cls["name"] for cls in await _workspace_classes(alice)]


async def test_a_refused_replace_saves_none_of_the_import(api_database) -> None:
    """Replace changes a field's type as the class editor would: refused while
    Things have values in it, and with it every class of the file."""

    alice = await member(api_database, "alice")
    await _with_server(alice)
    retyped = {**SERVER, "fields": [{"name": "CPU", "type": "number"}]}
    status, body, _ = await alice.call(
        "POST",
        "/api/classes/import",
        await _resolved(alice, _file(retyped, {"name": "Lamp"}), "replace"),
    )
    assert (status, _code(body)) == (409, "class.field_type_in_use")
    assert [cls["name"] for cls in await _workspace_classes(alice)] == ["Server"]


async def test_a_key_that_is_not_the_name_s_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    status, body, _ = await alice.call(
        "POST", "/api/classes/import/preview", {"file": _file({"key": "srv", "name": "Server"})}
    )
    assert status == 422 and "server" in json.dumps(body)


async def test_the_built_in_classes_field_order_goes_with_the_file_when_asked(
    api_database,
) -> None:
    """A workspace that moved the built-in classes' fields and added none
    writes their order only, as version 1; such a file (an old one too, whose
    order names a field this workspace lacks) imports as it always did."""

    alice = await member(api_database, "alice")
    await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {"order": ["serial_number", "quantity", "manufacturer", "model"]},
    )
    assert (await alice.ok("GET", "/api/classes/export"))["classes"] == []
    assert "builtin" not in await alice.ok("GET", "/api/classes/export")
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    assert file["version"] == 1
    assert file["builtin"] == [
        {"block": "details", "order": ["serial", "quantity", "maker", "model"]}
    ]

    old = _file()
    old["builtin"] = [
        {"block": "details", "order": ["serial", "colour", "quantity", "maker", "model"]}
    ]
    bob = await member(api_database, "bob")
    preview = await bob.ok("POST", "/api/classes/import/preview", {"file": old})
    assert preview["builtin"] == [
        {"block": "details", "name": "Details", "fields": [], "unknown": ["colour"]}
    ]
    done = await bob.ok("POST", "/api/classes/import", {"file": old})
    assert (done["builtin"], done["added_fields"]) == (["details"], [])
    details = next(
        item
        for item in (await bob.ok("GET", "/api/classes/builtin"))["items"]
        if item["key"] == "details"
    )
    assert details["order"] == ["serial_number", "quantity", "manufacturer", "model"]
    assert details["custom_fields"] == []


async def test_replace_refuses_a_class_changed_since_the_preview(api_database) -> None:
    """A field added after the preview would be deleted with its values, and
    the person was never shown it: the import says the class changed."""

    alice = await member(api_database, "alice")
    server, thing = await _with_server(alice)
    body = await _resolved(alice, _file(SERVER, WATCHER), "replace")

    edited = await alice.edit_class_ok(
        f"/api/classes/{server['id']}",
        {
            "name": "Server",
            "fields": [
                {"id": item["id"], "name": item["name"], "type": "text"}
                for item in server["fields"]
            ]
            + [{"name": "Serial", "type": "text"}],
        },
    )
    serial = edited["fields"][2]["id"]
    await alice.ok(
        "PUT",
        f"/api/things/{thing['id']}/fields",
        {"values": [{"field_id": serial, "value": "SN-1"}]},
    )

    status, reply, _ = await alice.call("POST", "/api/classes/import", body)
    assert (status, _code(reply)) == (409, "class.stale")
    after = await alice.ok("GET", f"/api/things/{thing['id']}")
    block = next(item for item in after["applied_classes"] if item["id"] == server["id"])
    assert {f["name"]: f["value"] for f in block["fields"]} == {
        "CPU": "EPYC",
        "Old": "x",
        "Serial": "SN-1",
    }
    assert [cls["name"] for cls in await _workspace_classes(alice)] == ["Server"]

    # Looked at again, the preview names Serial too, and Replace goes through.
    again = await _resolved(alice, _file(SERVER, WATCHER), "replace")
    preview = await alice.ok("POST", "/api/classes/import/preview", {"file": again["file"]})
    assert preview["conflicts"][0]["replace_drops"] == ["Old", "Serial"]
    await alice.ok("POST", "/api/classes/import", again)


async def test_an_export_holds_no_more_classes_than_an_import_takes(
    api_database, monkeypatch
) -> None:
    """Export refuses more classes than a file holds (the bound lowered here:
    a workspace of 501 classes is slow to make), and Import refuses a file of
    more than the contract's bound."""

    from app.application.classes import files

    monkeypatch.setattr(files, "MAX_CLASSES", 3)
    alice = await member(api_database, "alice")
    made = [
        await alice.ok("POST", "/api/classes", {"name": name, "fields": []})
        for name in ("Alpha", "Bravo", "Charlie", "Delta")
    ]

    status, body, _ = await alice.call("GET", "/api/classes/export")
    assert (status, _code(body)) == (422, "class.export_too_many")
    assert "4" in body["detail"]["message"] and "3" in body["detail"]["message"]

    chosen = "&".join(f"class_id={item['id']}" for item in made[:3])
    three = await alice.ok("GET", f"/api/classes/export?{chosen}")
    bob = await member(api_database, "bob")
    done = await bob.ok("POST", "/api/classes/import", {"file": three})
    assert [item["name"] for item in done["created"]] == ["Alpha", "Bravo", "Charlie"]

    # An import takes as many as an export writes, and a file of more is
    # refused whole as the request's validation does.
    many = {**three, "classes": [{"name": f"Class {n}"} for n in range(CLASS_FILE_MAX_CLASSES + 1)]}
    status, body, _ = await bob.call("POST", "/api/classes/import/preview", {"file": many})
    assert status == 422
    assert body["detail"][0]["loc"][-2:] == ["file", "classes"]
    assert [cls["name"] for cls in await _workspace_classes(bob)] == ["Alpha", "Bravo", "Charlie"]
