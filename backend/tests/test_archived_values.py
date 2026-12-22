"""Archived values: what a Thing held in a field it lost is kept, not dropped.

Removing a class from a Thing, deleting a class (with its Things detached), deleting
a field, or changing a field's type to one a value does not read as keeps the
value on the Thing as an archived value (``archived_values`` on its page), with
why. The same class (or a field of the same name in it) brings the value back
where it reads; Restore puts one into a matching field by hand, Delete drops it.
The search never finds them. Runs on SQLite and, with
``INATOR_TEST_POSTGRES_URL``, on PostgreSQL.
"""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, things_by_name
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _hdd(alice: Member, name: str = "HDD") -> dict:
    return await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": name,
            "fields": [
                {"name": "Capacity", "type": "number", "unit": "GB"},
                {"name": "Interface", "type": "text"},
            ],
        },
    )


async def _disk(alice: Member, cls: dict, name: str = "Disk A", **values: str) -> dict:
    fields = {item["name"]: item["id"] for item in cls["fields"]}
    thing = await alice.thing(name, class_ids=[cls["id"]])
    await alice.ok(
        "PUT",
        f"/api/things/{thing['id']}/fields",
        {"values": [{"field_id": fields[key], "value": value} for key, value in values.items()]},
    )
    return thing


async def _get(alice: Member, thing: dict) -> dict:
    return await alice.ok("GET", f"/api/things/{thing['id']}")


def _archived(thing: dict) -> dict[str, tuple[str, str]]:
    return {
        item["field_name"]: (item["value"], item["reason"]) for item in thing["archived_values"]
    }


def _values(thing: dict, class_name: str) -> dict[str, str | None]:
    block = next(b for b in thing["applied_classes"] if b["name"] == class_name)
    return {item["name"]: item["value"] for item in block["fields"]}


async def _events(alice: Member, thing: dict) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing['id']}/events", limit=100))["items"]


async def _found(alice: Member, query: str) -> list[str]:
    return [item["name"] for item in (await alice.ok("GET", "/api/things", q=query))["items"]]


async def test_a_removed_class_keeps_its_values_archived_and_brings_them_back(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    disk = await _disk(alice, hdd, Capacity="500", Interface="SATA-II")
    assert await _found(alice, "SATA-II") == ["Disk A"]

    await alice.ok("DELETE", f"/api/things/{disk['id']}/classes/{hdd['id']}")
    page = await _get(alice, disk)
    assert page["applied_classes"] == []
    assert _archived(page) == {
        "Capacity": ("500", "class_removed"),
        "Interface": ("SATA-II", "class_removed"),
    }
    capacity = next(i for i in page["archived_values"] if i["field_name"] == "Capacity")
    assert (capacity["class_name"], capacity["type"], capacity["unit"]) == ("HDD", "number", "GB")
    # Nothing of the Thing's has the fields: nowhere to restore them by hand.
    assert capacity["restore"] is None
    # The search reads the values a Thing has, never the archived ones.
    assert await _found(alice, "SATA-II") == []
    removed = next(e for e in await _events(alice, disk) if e["event_type"] == "class_removed")
    assert removed["payload"]["archived_values"] == 2
    assert removed["payload"]["dropped_values"] == 0

    # The same class again: its values come back, before any default.
    await alice.ok("POST", f"/api/things/{disk['id']}/classes", {"class_id": hdd["id"]})
    page = await _get(alice, disk)
    assert _values(page, "HDD") == {"Capacity": "500", "Interface": "SATA-II"}
    assert page["archived_values"] == []
    restored = next(e for e in await _events(alice, disk) if e["event_type"] == "values_restored")
    assert restored["payload"]["reason"] == "class_applied"
    assert {v["field"]: v["value"] for v in restored["payload"]["values"]} == {
        "Capacity": "500",
        "Interface": "SATA-II",
    }


async def test_a_deleted_field_is_archived_and_a_field_of_its_name_takes_it_back(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    disk = await _disk(alice, hdd, Capacity="500", Interface="SATA")
    other = await _disk(alice, hdd, "Disk B", Capacity="1000")
    capacity, interface = hdd["fields"]

    await alice.edit_class_ok(
        f"/api/classes/{hdd['id']}",
        {"name": "HDD", "fields": [{"id": interface["id"], "name": "Interface", "type": "text"}]},
    )
    assert _archived(await _get(alice, disk)) == {"Capacity": ("500", "field_deleted")}
    assert _archived(await _get(alice, other)) == {"Capacity": ("1000", "field_deleted")}
    entry = next(e for e in await _events(alice, disk) if e["event_type"] == "class_fields_removed")
    # Kept, not gone: History says archived, and drops nothing.
    assert entry["payload"]["archived_values"] == ["Capacity"]
    assert entry["payload"]["dropped_values"] == []

    # A date field of the name: 500 is no date, so it stays archived.
    saved = await alice.edit_class_ok(
        f"/api/classes/{hdd['id']}",
        {
            "name": "HDD",
            "fields": [
                {"id": interface["id"], "name": "Interface", "type": "text"},
                {"name": "capacity", "type": "date"},
            ],
        },
    )
    assert _values(await _get(alice, disk), "HDD")["capacity"] is None
    assert "Capacity" in _archived(await _get(alice, disk))

    # As a number again (any case), it reads: back on both Things.
    await alice.edit_class_ok(
        f"/api/classes/{hdd['id']}",
        {
            "name": "HDD",
            "fields": [
                {"id": interface["id"], "name": "Interface", "type": "text"},
                {"id": saved["fields"][1]["id"], "name": "CAPACITY", "type": "number"},
            ],
        },
    )
    assert _values(await _get(alice, disk), "HDD")["CAPACITY"] == "500"
    assert _values(await _get(alice, other), "HDD")["CAPACITY"] == "1000"
    assert (await _get(alice, disk))["archived_values"] == []
    assert capacity["id"] != saved["fields"][1]["id"]


async def test_a_type_change_archives_what_does_not_read_once_confirmed(api_database) -> None:
    alice = await member(api_database, "alice")
    lens = await alice.ok(
        "POST", "/api/classes", {"name": "Lens", "fields": [{"name": "Serviced", "type": "text"}]}
    )
    (when,) = lens["fields"]
    a = await _disk(alice, lens, "A", Serviced="2026-11-29")
    b = await _disk(alice, lens, "B", Serviced="last spring")
    as_date = {"name": "Lens", "fields": [{"id": when["id"], "name": "Serviced", "type": "date"}]}

    status, body, _ = await alice.edit_class(f"/api/classes/{lens['id']}", as_date)
    assert status == 409 and body["detail"]["code"] == "class.field_type_in_use"
    assert body["detail"]["params"]["unconverted_count"] == 1
    assert body["detail"]["params"]["archivable"] is True

    await alice.edit_class_ok(
        f"/api/classes/{lens['id']}", {**as_date, "archive_unconverted": True}
    )
    assert _values(await _get(alice, a), "Lens") == {"Serviced": "2026-11-29"}
    page_b = await _get(alice, b)
    assert _values(page_b, "Lens") == {"Serviced": None}
    assert _archived(page_b) == {"Serviced": ("last spring", "type_changed")}
    # The field is there but cannot hold it: no restore by hand either.
    assert page_b["archived_values"][0]["restore"] is None
    entry = next(e for e in await _events(alice, b) if e["event_type"] == "values_archived")
    assert entry["payload"]["reason"] == "type_changed"
    assert entry["payload"]["values"] == [
        {"field": "Serviced", "value": "last spring", "type": "text"}
    ]

    # Text again: B's empty field takes it back; A keeps its own.
    await alice.edit_class_ok(
        f"/api/classes/{lens['id']}",
        {"name": "Lens", "fields": [{"id": when["id"], "name": "Serviced", "type": "text"}]},
    )
    assert _values(await _get(alice, b), "Lens") == {"Serviced": "last spring"}
    assert _values(await _get(alice, a), "Lens") == {"Serviced": "2026-11-29"}


async def test_text_to_number_keeps_what_reads_and_archives_the_rest(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await alice.ok(
        "POST", "/api/classes", {"name": "Box", "fields": [{"name": "Size", "type": "text"}]}
    )
    (size,) = box["fields"]
    five = await _disk(alice, box, "Five", Size="5")
    word = await _disk(alice, box, "Word", Size="abc")
    half = await _disk(alice, box, "Half", Size="1.5")
    as_number = {"name": "Box", "fields": [{"id": size["id"], "name": "Size", "type": "number"}]}

    # Asked first, saying how many of the values do not read as a number.
    status, body, _ = await alice.edit_class(f"/api/classes/{box['id']}", as_number)
    assert status == 409 and body["detail"]["code"] == "class.field_type_in_use"
    params = body["detail"]["params"]
    assert (params["values_count"], params["unconverted_count"]) == (3, 1)
    assert params["archivable"] is True

    await alice.edit_class_ok(
        f"/api/classes/{box['id']}", {**as_number, "archive_unconverted": True}
    )
    assert _values(await _get(alice, five), "Box") == {"Size": "5"}
    assert _values(await _get(alice, half), "Box") == {"Size": "1.5"}
    # Numbers now: the search compares them as numbers.
    assert sorted(await _found(alice, "box.size>=1")) == ["Five", "Half"]
    changed = next(e for e in await _events(alice, half) if e["event_type"] == "fields_changed")
    assert changed["payload"]["reason"] == "type_changed"
    assert changed["payload"]["changes"][0]["from_type"] == "text"
    page = await _get(alice, word)
    assert _values(page, "Box") == {"Size": None}
    assert _archived(page) == {"Size": ("abc", "type_changed")}

    # Text again: abc comes back; the numbers stay as they read.
    await alice.edit_class_ok(
        f"/api/classes/{box['id']}",
        {"name": "Box", "fields": [{"id": size["id"], "name": "Size", "type": "text"}]},
    )
    assert _values(await _get(alice, word), "Box") == {"Size": "abc"}
    assert (await _get(alice, word))["archived_values"] == []
    assert _values(await _get(alice, five), "Box") == {"Size": "5"}


async def test_a_type_change_every_value_reads_as_asks_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await alice.ok(
        "POST", "/api/classes", {"name": "Box", "fields": [{"name": "Size", "type": "number"}]}
    )
    (size,) = box["fields"]
    a = await _disk(alice, box, "A", Size="5")
    b = await _disk(alice, box, "B", Size="2.5")
    await alice.edit_class_ok(
        f"/api/classes/{box['id']}",
        {"name": "Box", "fields": [{"id": size["id"], "name": "Size", "type": "text"}]},
    )
    assert _values(await _get(alice, a), "Box") == {"Size": "5"}
    assert _values(await _get(alice, b), "Box") == {"Size": "2.5"}
    assert (await _get(alice, b))["archived_values"] == []


async def test_a_choice_option_left_out_archives_its_values_once_confirmed(api_database) -> None:
    alice = await member(api_database, "alice")
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "fields": [{"name": "Mount", "type": "choice", "options": ["EF", "E", "RF"]}],
        },
    )
    (mount,) = cls["fields"]
    thing = await _disk(alice, cls, "A", Mount="EF")
    await _disk(alice, cls, "B", Mount="EF")
    other = await _disk(alice, cls, "C", Mount="E")
    only_rf = {
        "name": "Lens",
        "fields": [{"id": mount["id"], "name": "Mount", "type": "choice", "options": ["RF"]}],
    }
    status, body, _ = await alice.edit_class(f"/api/classes/{cls['id']}", only_rf)
    assert status == 409 and body["detail"]["code"] == "class.option_in_use"
    assert body["detail"]["params"]["archivable"] is True
    # Every value of a left-out option is counted: what the confirm archives.
    assert body["detail"]["params"]["unconverted_count"] == 3
    await alice.edit_class_ok(f"/api/classes/{cls['id']}", {**only_rf, "archive_unconverted": True})
    assert _archived(await _get(alice, thing)) == {"Mount": ("EF", "option_removed")}
    assert _archived(await _get(alice, other)) == {"Mount": ("E", "option_removed")}


async def test_restore_by_hand_into_a_field_of_the_name_and_delete(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    ssd = await _hdd(alice, "SSD")
    disk = await _disk(alice, hdd, Capacity="500", Interface="SATA")
    await alice.ok("DELETE", f"/api/things/{disk['id']}/classes/{hdd['id']}")
    await alice.ok("POST", f"/api/things/{disk['id']}/classes", {"class_id": ssd["id"]})
    page = await _get(alice, disk)
    # Another class's fields are no automatic match: they stay archived…
    assert set(_archived(page)) == {"Capacity", "Interface"}
    # …and Restore says where they would go.
    capacity = next(i for i in page["archived_values"] if i["field_name"] == "Capacity")
    assert capacity["restore"]["class_name"] == "SSD"
    assert capacity["restore"]["field_name"] == "Capacity"
    assert capacity["restore"]["current"] is None

    page = await alice.ok(
        "POST", f"/api/things/{disk['id']}/archived-values/{capacity['id']}/restore"
    )
    assert _values(page, "SSD")["Capacity"] == "500"
    assert set(_archived(page)) == {"Interface"}
    restored = next(e for e in await _events(alice, disk) if e["event_type"] == "values_restored")
    assert restored["payload"]["reason"] == "by_hand"
    assert restored["payload"]["class"]["name"] == "SSD"

    interface = page["archived_values"][0]
    page = await alice.ok("DELETE", f"/api/things/{disk['id']}/archived-values/{interface['id']}")
    assert page["archived_values"] == []
    deleted = next(
        e for e in await _events(alice, disk) if e["event_type"] == "archived_values_deleted"
    )
    assert deleted["payload"]["values"][0]["field"] == "Interface"
    status, body, _ = await alice.call(
        "DELETE", f"/api/things/{disk['id']}/archived-values/{interface['id']}"
    )
    assert status == 404 and body["detail"]["code"] == "thing.archived_value_not_found"

    # Another workspace's member cannot see or touch them.
    bob = await member(api_database, "bob")
    status, _body, _ = await bob.call(
        "POST", f"/api/things/{disk['id']}/archived-values/{capacity['id']}/restore"
    )
    assert status == 404


async def test_restore_without_a_field_that_reads_it_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    disk = await _disk(alice, hdd, Capacity="500")
    await alice.ok("DELETE", f"/api/things/{disk['id']}/classes/{hdd['id']}")
    (item,) = (await _get(alice, disk))["archived_values"]
    status, body, _ = await alice.call(
        "POST", f"/api/things/{disk['id']}/archived-values/{item['id']}/restore"
    )
    assert status == 409 and body["detail"]["code"] == "thing.archived_value_no_field"


async def test_a_deleted_class_keeps_values_and_one_of_its_name_takes_them_back(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    disk = await _disk(alice, hdd, Capacity="500")
    await alice.ok("DELETE", f"/api/classes/{hdd['id']}", detach="true")
    assert _archived(await _get(alice, disk)) == {"Capacity": ("500", "class_deleted")}

    again = await _hdd(alice)
    await alice.ok("POST", f"/api/things/{disk['id']}/classes", {"class_id": again["id"]})
    page = await _get(alice, disk)
    assert _values(page, "HDD")["Capacity"] == "500"
    assert page["archived_values"] == []


async def test_delete_archived_values_in_a_delete_confirmation(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    disk = await _disk(alice, hdd, Capacity="500", Interface="SATA")
    capacity, interface = hdd["fields"]

    # A field deleted with its values: nothing archived.
    await alice.edit_class_ok(
        f"/api/classes/{hdd['id']}",
        {
            "name": "HDD",
            "fields": [{"id": interface["id"], "name": "Interface", "type": "text"}],
            "discard_values": True,
        },
    )
    assert (await _get(alice, disk))["archived_values"] == []
    removed = next(
        e for e in await _events(alice, disk) if e["event_type"] == "class_fields_removed"
    )
    assert removed["payload"]["dropped_values"] == ["Capacity"]
    assert "archived_values" not in removed["payload"]

    # Archived on one Thing, then the class deleted with "Delete archived values".
    other = await _disk(alice, hdd, "Disk B", Interface="NVMe")
    await alice.ok("DELETE", f"/api/things/{other['id']}/classes/{hdd['id']}")
    assert set(_archived(await _get(alice, other))) == {"Interface"}
    await alice.ok("DELETE", f"/api/classes/{hdd['id']}", detach="true", discard_values="true")
    assert (await _get(alice, other))["archived_values"] == []
    assert (await _get(alice, disk))["archived_values"] == []
    removed = next(e for e in await _events(alice, disk) if e["event_type"] == "class_removed")
    assert removed["payload"]["dropped_values"] == 1
    assert capacity["id"]


async def test_bulk_class_apply_brings_archived_values_back(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    a = await _disk(alice, hdd, "A", Capacity="500")
    b = await _disk(alice, hdd, "B", Capacity="250")
    for thing in (a, b):
        await alice.ok("DELETE", f"/api/things/{thing['id']}/classes/{hdd['id']}")
    await alice.ok(
        "POST",
        "/api/things:bulk",
        {"action": "class", "ids": [a["id"], b["id"]], "class_id": hdd["id"]},
    )
    assert _values(await _get(alice, a), "HDD")["Capacity"] == "500"
    assert _values(await _get(alice, b), "HDD")["Capacity"] == "250"


async def test_a_bulk_edit_undo_does_not_write_into_an_archived_field(api_database) -> None:
    """The undo puts back what the edit changed only while each Thing holds what
    it wrote: one whose class was removed since (its value archived) is changed."""

    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    a = await _disk(alice, hdd, "A", Interface="SATA")
    interface = hdd["fields"][1]["id"]
    body = await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {"ids": [a["id"]], "edit": {"field_values": [{"field_id": interface, "value": "SAS"}]}},
    )
    await alice.ok("DELETE", f"/api/things/{a['id']}/classes/{hdd['id']}")
    status, _body, _ = await alice.call("POST", f"/api/things:bulk-edit/{body['edit_id']}/undo")
    assert status == 409
    page = await _get(alice, a)
    assert page["applied_classes"] == []
    assert _archived(page) == {"Interface": ("SAS", "class_removed")}


async def test_own_export_and_import_keep_archived_values(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    disk = await _disk(alice, hdd, Capacity="500", Interface="SATA")
    await alice.ok("DELETE", f"/api/things/{disk['id']}/classes/{hdd['id']}")

    export = await fetch_export(alice)
    (thing,) = [t for t in export.document["things"] if t["name"] == "Disk A"]
    assert {(v["class"], v["field"], v["value"]) for v in thing["archived_values"]} == {
        ("HDD", "Capacity", "500"),
        ("HDD", "Interface", "SATA"),
    }

    bob = await member(api_database, "bob")
    done = await import_own(api_database, bob, export.raw)
    assert done["status"] == "done"
    imported = (await things_by_name(bob))["Disk A"]
    assert _archived(imported) == {
        "Capacity": ("500", "class_removed"),
        "Interface": ("SATA", "class_removed"),
    }
    # The HDD class came with them, though no Thing has it: it takes them
    # back, as Alice's would.
    (theirs,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert theirs["name"] == "HDD"
    await bob.ok("POST", f"/api/things/{imported['id']}/classes", {"class_id": theirs["id"]})
    page = await _get(bob, imported)
    assert _values(page, "HDD") == {"Capacity": "500", "Interface": "SATA"}
