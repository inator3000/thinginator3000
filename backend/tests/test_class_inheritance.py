"""Class inheritance: SSD extends Storage.

A class has at most one parent; a Thing of SSD has every Storage field (shown
first, "from Storage") and counts as Storage wherever a class is matched: the
search, a slot's accepted classes, name templates, follow and copy. A Thing
given both keeps SSD with Storage under it; Storage comes and goes with SSD.
Changing a class's parent moves the values like a class change, archiving
what is lost. Runs on SQLite and, with ``INATOR_TEST_POSTGRES_URL``, on
PostgreSQL.
"""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, own_zip
from tests.test_workspaces_api import personal_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _storage(alice: Member) -> tuple[dict, dict]:
    storage = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Storage",
            "name_template": "{class} {Capacity}",
            "fields": [
                {"name": "Capacity", "type": "number", "unit": "GB"},
                {"name": "Interface", "type": "text", "default": "SATA"},
            ],
        },
    )
    ssd = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "SSD",
            "parent_id": storage["id"],
            "fields": [{"name": "TBW", "type": "number"}],
        },
    )
    return storage, ssd


def _ids(cls: dict) -> dict[str, str]:
    return {item["name"]: item["id"] for item in [*cls["inherited_fields"], *cls["fields"]]}


async def _get(alice: Member, thing: dict) -> dict:
    return await alice.ok("GET", f"/api/things/{thing['id']}")


def _blocks(thing: dict) -> list[tuple[str, list[tuple[str, str | None]]]]:
    return [
        (
            block["name"],
            [
                (item["name"], item["from_class"]["name"] if item["from_class"] else None)
                for item in block["fields"]
            ],
        )
        for block in thing["applied_classes"]
    ]


def _values(thing: dict) -> dict[str, str | None]:
    return {
        item["name"]: item["value"]
        for block in thing["applied_classes"]
        for item in block["fields"]
    }


async def _names(alice: Member, query: str) -> list[str]:
    page = await alice.ok("GET", "/api/things", q=query, sort="name")
    return sorted(item["name"] for item in page["items"])


async def _events(alice: Member, thing: dict) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing['id']}/events", limit=100))["items"]


async def test_a_child_has_its_parents_fields_first(api_database) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    assert ssd["parent"] == {"id": storage["id"], "name": "Storage"}
    assert [(f["name"], f["from_class"]["name"]) for f in ssd["inherited_fields"]] == [
        ("Capacity", "Storage"),
        ("Interface", "Storage"),
    ]
    assert [f["name"] for f in ssd["fields"]] == ["TBW"]

    disk = await alice.thing(
        "Disk",
        class_ids=[ssd["id"]],
        field_values=[
            {"field_id": _ids(ssd)["Capacity"], "value": "512"},
            {"field_id": _ids(ssd)["TBW"], "value": "600"},
        ],
    )
    page = await _get(alice, disk)
    assert _blocks(page) == [
        ("SSD", [("Capacity", "Storage"), ("Interface", "Storage"), ("TBW", None)])
    ]
    # The parent's default fills in as the child is applied.
    assert _values(page) == {"Capacity": "512", "Interface": "SATA", "TBW": "600"}
    assert [c["name"] for c in page["classes"]] == ["SSD"]
    # Storage counts it: its Things are Storage's too.
    assert (await alice.ok("GET", f"/api/classes/{storage['id']}"))["things_count"] == 1


async def test_a_child_counts_as_its_parent_in_search_and_slots(api_database) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    await alice.thing("Crucial", class_ids=[ssd["id"]])
    await alice.thing("Spinner", class_ids=[storage["id"]])
    await alice.thing("Cable")
    assert await _names(alice, "class:Storage") == ["Crucial", "Spinner"]
    assert await _names(alice, "class:SSD") == ["Crucial"]

    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [{"name": "Disks", "type": "item", "accepts_class_ids": [storage["id"]]}],
        },
    )
    host = await alice.thing("eva", class_ids=[server["id"]])
    slot = server["fields"][0]["id"]
    found = await alice.ok("GET", f"/api/things/{host['id']}/slots/{slot}/candidates")
    assert sorted(x["thing"]["name"] for x in found["accepted"]) == ["Crucial", "Spinner"]
    inside = await alice.thing(
        "Inside", class_ids=[ssd["id"]], parent_id=host["id"], slot_field_id=slot
    )
    assert (await _get(alice, inside))["slot"]["off_class"] is False
    assert _values(await _get(alice, host)) == {"Disks": None}
    disks = (await _get(alice, host))["applied_classes"][0]["fields"][0]["slot"]
    assert disks["off_class_ids"] == []


async def test_the_childs_template_wins_otherwise_the_parents(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    disk = await alice.thing(
        "",
        class_ids=[ssd["id"]],
        field_values=[{"field_id": _ids(ssd)["Capacity"], "value": "512"}],
    )
    # Storage's template, the class being SSD.
    assert (await _get(alice, disk))["name"] == "SSD 512 GB"
    await alice.edit_class_ok(
        f"/api/classes/{ssd['id']}",
        {
            "name": "SSD",
            "name_template": "{class} {Capacity} {TBW}",
            "fields": [{"id": ssd["fields"][0]["id"], "name": "TBW", "type": "number"}],
        },
    )
    await alice.ok(
        "PUT",
        f"/api/things/{disk['id']}/fields",
        {"values": [{"field_id": _ids(ssd)["TBW"], "value": "600"}]},
    )
    assert (await _get(alice, disk))["name"] == "SSD 512 GB 600"


async def test_a_childs_field_follows_a_parents(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    capacity = _ids(ssd)["Capacity"]
    ssd = await alice.edit_class_ok(
        f"/api/classes/{ssd['id']}",
        {
            "name": "SSD",
            "fields": [
                {"id": ssd["fields"][0]["id"], "name": "TBW", "type": "number"},
                {"name": "Size", "type": "number", "follows": {"field_id": capacity}},
            ],
        },
    )
    disk = await alice.thing(
        "Disk", class_ids=[ssd["id"]], field_values=[{"field_id": capacity, "value": "256"}]
    )
    assert _values(await _get(alice, disk))["Size"] == "256"
    await alice.ok(
        "PUT",
        f"/api/things/{disk['id']}/fields",
        {"values": [{"field_id": capacity, "value": "1024"}]},
    )
    assert _values(await _get(alice, disk))["Size"] == "1024"


async def test_given_both_a_thing_keeps_the_child_and_the_parent_goes_with_it(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    disk = await alice.thing(
        "Disk",
        class_ids=[storage["id"]],
        field_values=[{"field_id": _ids(storage)["Capacity"], "value": "512"}],
    )
    await alice.ok("POST", f"/api/things/{disk['id']}/classes", {"class_id": ssd["id"]})
    page = await _get(alice, disk)
    # Shown once, under SSD; the value stays.
    assert [name for name, _fields in _blocks(page)] == ["SSD"]
    assert _values(page)["Capacity"] == "512"

    status, body, _ = await alice.call(
        "DELETE", f"/api/things/{disk['id']}/classes/{storage['id']}"
    )
    assert status == 409 and body["detail"]["code"] == "thing.class_inherited"
    assert body["detail"]["params"] == {"class": "Storage", "via": "SSD"}

    page = await alice.ok("DELETE", f"/api/things/{disk['id']}/classes/{ssd['id']}")
    assert page["applied_classes"] == []
    # Storage went with SSD; its values are archived, not lost.
    assert {i["field_name"] for i in page["archived_values"]} == {"Capacity", "Interface"}


async def test_changing_the_parent_moves_values_and_archives_what_is_lost(api_database) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    flash = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Flash", "fields": [{"name": "Cells", "type": "text", "default": "TLC"}]},
    )
    disk = await alice.thing(
        "Disk",
        class_ids=[ssd["id"]],
        field_values=[{"field_id": _ids(ssd)["Capacity"], "value": "512"}],
    )
    own_field = {"id": ssd["fields"][0]["id"], "name": "TBW", "type": "number"}
    # Asked first, with the count of Things it changes; nothing changes yet.
    status, body, _ = await alice.edit_class(
        f"/api/classes/{ssd['id']}",
        {"name": "SSD", "parent_id": flash["id"], "fields": [own_field]},
    )
    assert (status, body["detail"]["code"]) == (409, "class.parent_change_unconfirmed")
    assert body["detail"]["params"] == {"things": 1}
    assert _values(await _get(alice, disk))["Capacity"] == "512"
    await alice.edit_class_ok(
        f"/api/classes/{ssd['id']}",
        {
            "name": "SSD",
            "parent_id": flash["id"],
            "fields": [own_field],
            "confirm_parent_change": True,
        },
    )
    page = await _get(alice, disk)
    assert _blocks(page) == [("SSD", [("Cells", "Flash"), ("TBW", None)])]
    assert _values(page)["Cells"] == "TLC"
    assert {i["field_name"]: i["value"] for i in page["archived_values"]} == {
        "Capacity": "512",
        "Interface": "SATA",
    }
    removed = next(e for e in await _events(alice, disk) if e["event_type"] == "class_removed")
    assert removed["payload"]["class"]["name"] == "Storage"
    assert removed["payload"]["reason"] == "parent_changed"
    assert await _names(alice, "class:Storage") == []

    # Back under Storage: its values come back from the archive.
    await alice.edit_class_ok(
        f"/api/classes/{ssd['id']}",
        {
            "name": "SSD",
            "parent_id": storage["id"],
            "fields": [own_field],
            "confirm_parent_change": True,
        },
    )
    page = await _get(alice, disk)
    assert _values(page)["Capacity"] == "512"
    assert await _names(alice, "class:Storage") == ["Disk"]

    # A PUT that leaves parent_id out keeps it.
    kept = await alice.edit_class_ok(
        f"/api/classes/{ssd['id']}", {"name": "SSD", "fields": [own_field]}
    )
    assert kept["parent"]["name"] == "Storage"


async def test_no_loops_no_deep_chains_no_shared_field_names(api_database) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    status, body, _ = await alice.edit_class(
        f"/api/classes/{storage['id']}",
        {"name": "Storage", "parent_id": ssd["id"], "fields": []},
    )
    assert (status, body["detail"]["code"]) == (409, "class.parent_loop")

    chain = [ssd]
    for level in range(3):
        chain.append(
            await alice.ok(
                "POST", "/api/classes", {"name": f"Level {level}", "parent_id": chain[-1]["id"]}
            )
        )
    # Storage, SSD, Level 0..2 is five: a sixth is refused.
    status, body, _ = await alice.call(
        "POST", "/api/classes", {"name": "Too deep", "parent_id": chain[-1]["id"]}
    )
    assert (status, body["detail"]["code"]) == (409, "class.parent_too_deep")
    assert body["detail"]["params"] == {"most": 5}

    status, body, _ = await alice.call(
        "POST",
        "/api/classes",
        {
            "name": "NVMe",
            "parent_id": storage["id"],
            "fields": [{"name": "capacity", "type": "text"}],
        },
    )
    assert (status, body["detail"]["code"]) == (409, "class.field_inherited")
    # Nor may the parent take a field its child has.
    status, body, _ = await alice.edit_class(
        f"/api/classes/{storage['id']}",
        {"name": "Storage", "fields": [{"name": "TBW", "type": "number"}]},
    )
    assert (status, body["detail"]["code"]) == (409, "class.field_inherited")

    bob = await member(api_database, "bob")
    status, body, _ = await bob.call(
        "POST", "/api/classes", {"name": "Mine", "parent_id": storage["id"]}
    )
    assert (status, body["detail"]["code"]) == (404, "class.parent_not_found")


async def test_deleting_a_class_in_a_chain(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    nvme = await alice.ok("POST", "/api/classes", {"name": "NVMe", "parent_id": ssd["id"]})
    fast = await alice.thing("Fast", class_ids=[nvme["id"]])
    sata = await alice.thing("Sata", class_ids=[ssd["id"]])

    # SSD in the middle goes: NVMe extends Storage now; Sata stays Storage.
    await alice.ok("DELETE", f"/api/classes/{ssd['id']}", detach="true")
    assert (await alice.ok("GET", f"/api/classes/{nvme['id']}"))["parent"]["name"] == "Storage"
    assert [name for name, _f in _blocks(await _get(alice, fast))] == ["NVMe"]
    assert [c["name"] for c in (await _get(alice, sata))["classes"]] == ["Storage"]
    assert await _names(alice, "class:Storage") == ["Fast", "Sata"]


async def test_default_and_bulk_classes_bring_their_parents(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    home = await personal_id(alice)
    await alice.ok("PUT", f"/api/workspaces/{home}/default-classes", {"class_ids": [ssd["id"]]})
    made = await alice.thing("Made")
    assert _values(await _get(alice, made))["Interface"] == "SATA"

    plain = await alice.thing("Plain", class_ids=[])
    await alice.ok(
        "POST", "/api/things:bulk", {"action": "class", "ids": [plain["id"]], "class_id": ssd["id"]}
    )
    assert await _names(alice, "class:Storage") == ["Made", "Plain"]


async def test_a_class_without_things_changes_its_parent_unasked(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    moved = await alice.edit_class_ok(
        f"/api/classes/{ssd['id']}",
        {
            "name": "SSD",
            "parent_id": None,
            "fields": [{"id": ssd["fields"][0]["id"], "name": "TBW", "type": "number"}],
        },
    )
    assert moved["parent"] is None and moved["inherited_fields"] == []


async def test_a_parents_required_field_makes_a_childs_thing_need_attention(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    storage = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Storage", "fields": [{"name": "Capacity", "type": "number", "required": True}]},
    )
    ssd = await alice.ok("POST", "/api/classes", {"name": "SSD", "parent_id": storage["id"]})
    await alice.thing("Empty disk", class_ids=[ssd["id"]])
    await alice.thing(
        "Full disk",
        class_ids=[ssd["id"]],
        field_values=[{"field_id": _ids(ssd)["Capacity"], "value": "1"}],
    )
    assert await _names(alice, "is:incomplete") == ["Empty disk"]
    assert await _names(alice, "class:Storage is:incomplete") == ["Empty disk"]


async def test_a_class_file_carries_extends_and_brings_the_parent_first(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    file = await alice.ok("GET", "/api/classes/export", class_id=ssd["id"])
    assert file["version"] == 4
    by_key = {item["key"]: item for item in file["classes"]}
    assert by_key["ssd"]["extends"] == "storage"
    assert "extends" not in by_key["storage"] or by_key["storage"]["extends"] is None

    # The child listed before its parent still imports, the parent made first.
    file["classes"].sort(key=lambda item: item["key"] != "ssd")
    bob = await member(api_database, "bob")
    await bob.ok("POST", "/api/classes/import", {"file": file})
    classes = {c["name"]: c for c in (await bob.ok("GET", "/api/classes"))["items"]}
    made = await bob.ok("GET", f"/api/classes/{classes['SSD']['id']}")
    assert made["parent"]["name"] == "Storage"
    assert [f["name"] for f in made["inherited_fields"]] == ["Capacity", "Interface"]

    # A file whose class extends one it neither has nor finds here is refused.
    lone = {**file, "classes": [by_key["ssd"]]}
    carol = await member(api_database, "carol")
    status, _body, _ = await carol.call("POST", "/api/classes/import", {"file": lone})
    assert status in (409, 422)
    assert (await carol.ok("GET", "/api/classes"))["items"] == []


async def test_an_own_export_brings_the_parent_and_the_things_back(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    await alice.thing(
        "Disk",
        class_ids=[ssd["id"]],
        field_values=[{"field_id": _ids(ssd)["Capacity"], "value": "512"}],
    )
    bob = await member(api_database, "bob")
    await import_own(api_database, bob, (await fetch_export(alice)).raw)
    classes = {c["name"]: c for c in (await bob.ok("GET", "/api/classes"))["items"]}
    made = await bob.ok("GET", f"/api/classes/{classes['SSD']['id']}")
    assert made["parent"]["name"] == "Storage"
    assert await _names(bob, "class:Storage") == ["Disk"]
    (disk,) = (await bob.ok("GET", "/api/things", q="Disk"))["items"]
    page = await _get(bob, disk)
    assert [name for name, _f in _blocks(page)] == ["SSD"]
    assert _values(page)["Capacity"] == "512"


async def test_a_class_extending_it_may_not_share_a_name_with_its_new_parent(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    nvme = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "NVMe", "parent_id": ssd["id"], "fields": [{"name": "Cells", "type": "text"}]},
    )
    flash = await alice.ok(
        "POST", "/api/classes", {"name": "Flash", "fields": [{"name": "cells", "type": "text"}]}
    )
    own_field = {"id": ssd["fields"][0]["id"], "name": "TBW", "type": "number"}
    # SSD under Flash would give NVMe two fields named Cells.
    status, body, _ = await alice.edit_class(
        f"/api/classes/{ssd['id']}",
        {"name": "SSD", "parent_id": flash["id"], "fields": [own_field]},
    )
    assert (status, body["detail"]["code"]) == (409, "class.field_inherited")
    assert body["detail"]["params"]["class"] == "Flash"
    fields = await alice.ok("GET", f"/api/classes/{nvme['id']}")
    assert [f["name"] for f in [*fields["inherited_fields"], *fields["fields"]]] == [
        "Capacity",
        "Interface",
        "TBW",
        "Cells",
    ]


async def test_removing_a_class_with_the_class_it_extends_removes_both(api_database) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    disk = await alice.thing("Disk", class_ids=[ssd["id"]])
    page = await alice.ok(
        "PATCH",
        f"/api/things/{disk['id']}",
        {"remove_class_ids": [ssd["id"], storage["id"]]},
    )
    assert page["applied_classes"] == []
    assert await _names(alice, "class:Storage") == []


async def _replace(alice: Member, *classes: dict) -> tuple[int, dict]:
    """A class file replacing the workspace's classes of those names with ``classes``."""

    file = {"kind": "classes", "version": 4, "classes": list(classes)}
    preview = await alice.ok("POST", "/api/classes/import/preview", {"file": file})
    resolutions = {
        item["key"]: {"choice": "replace", "updated_at": item["updated_at"]}
        for item in preview["conflicts"]
    }
    status, body, _ = await alice.call(
        "POST", "/api/classes/import", {"file": file, "resolutions": resolutions}
    )
    return status, body


async def test_a_class_file_replace_keeps_names_apart_along_the_chain(api_database) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    nvme = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "NVMe", "parent_id": ssd["id"], "fields": [{"name": "Cells", "type": "text"}]},
    )
    # Storage replaced with a field NVMe (two below) already has: refused.
    status, body = await _replace(
        alice,
        {
            "key": "storage",
            "name": "Storage",
            "fields": [
                {"key": "capacity", "name": "Capacity", "type": "number", "unit": "GB"},
                {"key": "cells", "name": "Cells", "type": "text"},
            ],
        },
    )
    assert (status, body["detail"]["code"]) == (409, "class.field_inherited")
    # SSD replaced with a field Storage (above) has, same parent: refused too.
    status, body = await _replace(
        alice,
        {
            "key": "ssd",
            "name": "SSD",
            "extends": "storage",
            "fields": [
                {"key": "tbw", "name": "TBW", "type": "number"},
                {"key": "capacity", "name": "capacity", "type": "number"},
            ],
        },
    )
    assert (status, body["detail"]["code"]) == (409, "class.field_inherited")
    # Nothing of either saved.
    made = await alice.ok("GET", f"/api/classes/{nvme['id']}")
    assert [f["name"] for f in [*made["inherited_fields"], *made["fields"]]] == [
        "Capacity",
        "Interface",
        "TBW",
        "Cells",
    ]
    assert [
        f["name"] for f in (await alice.ok("GET", f"/api/classes/{storage['id']}"))["fields"]
    ] == [
        "Capacity",
        "Interface",
    ]


async def test_an_own_import_leaves_a_child_unlinked_when_names_clash(api_database) -> None:
    alice = await member(api_database, "alice")
    _storage_cls, ssd = await _storage(alice)
    await alice.thing("Disk", class_ids=[ssd["id"]])
    document = (await fetch_export(alice)).document
    bob = await member(api_database, "bob")
    # A hand-made export: the child listed first, with a field its parent has.
    classes = document["classes"]
    child = next(c for c in classes if c["name"] == "SSD")
    child["fields"].append({**child["fields"][0], "id": "f-clash", "name": "capacity"})
    classes.sort(key=lambda c: c["name"] != "SSD")
    await import_own(
        api_database,
        bob,
        own_zip(document["things"], classes=classes, builtin=document.get("builtin")),
    )
    made = {c["name"]: c for c in (await bob.ok("GET", "/api/classes"))["items"]}
    assert made["SSD"]["parent"] is None
    assert {f["name"] for f in made["SSD"]["fields"]} == {"TBW", "capacity"}
    assert ssd["parent"]["name"] == "Storage"


async def test_a_class_file_is_checked_as_it_leaves_the_chain(api_database) -> None:
    alice = await member(api_database, "alice")
    storage, ssd = await _storage(alice)
    flash = await alice.ok("POST", "/api/classes", {"name": "Flash", "fields": []})
    disk = await alice.thing("Disk", class_ids=[ssd["id"]])
    # One file moves SSD under Flash and gives Storage a TBW: valid once both
    # are done, whatever order the file lists them in.
    status, body = await _replace(
        alice,
        {
            "key": "storage",
            "name": "Storage",
            "fields": [
                {"key": "capacity", "name": "Capacity", "type": "number", "unit": "GB"},
                {"key": "tbw", "name": "TBW", "type": "number"},
            ],
        },
        {
            "key": "ssd",
            "name": "SSD",
            "extends": "flash",
            "fields": [{"key": "tbw", "name": "TBW", "type": "number"}],
        },
        {"key": "flash", "name": "Flash", "fields": []},
    )
    assert status == 200, body
    made = await alice.ok("GET", f"/api/classes/{ssd['id']}")
    assert made["parent"] == {"id": flash["id"], "name": "Flash"}
    assert [
        f["name"] for f in (await alice.ok("GET", f"/api/classes/{storage['id']}"))["fields"]
    ] == [
        "Capacity",
        "TBW",
    ]
    # Its Thing moved with it: no longer Storage.
    assert await _names(alice, "class:Storage") == []
    assert await _names(alice, "class:Flash") == ["Disk"]
    assert disk["name"] == "Disk"
