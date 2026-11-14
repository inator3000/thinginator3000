"""A slot that accepts several classes (Storage: HDD, SSD, NVMe), as a client
sees it: the class keeps the list in order, a Thing of any of them fits
(the rest still go in, flagged), the fill offers each first, and a class
that goes leaves the others.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database (the release gate's PostgreSQL leg).
"""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, own_zip
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _storage(alice) -> dict:
    """HDD, SSD and NVMe; a Server whose Storage slot accepts SSD and HDD (in that order)."""

    drives = {
        name: await alice.ok("POST", "/api/classes", {"name": name})
        for name in ("HDD", "SSD", "NVMe")
    }
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {
                    "name": "Storage",
                    "type": "item",
                    "accepts_class_ids": [drives["SSD"]["id"], drives["HDD"]["id"]],
                }
            ],
        },
    )
    return {"drives": drives, "server": server, "storage": server["fields"][0]}


def _names(refs: list[dict]) -> list[str]:
    return [ref["name"] for ref in refs]


async def test_a_slot_keeps_its_accepted_classes_in_order(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _storage(alice)
    assert _names(c["storage"]["accepts_classes"]) == ["SSD", "HDD"]

    drives = c["drives"]
    edited = await alice.ok(
        "PUT",
        f"/api/classes/{c['server']['id']}",
        {
            "name": "Server",
            "fields": [
                {
                    "id": c["storage"]["id"],
                    "name": "Storage",
                    "type": "item",
                    "accepts_class_ids": [
                        drives["NVMe"]["id"],
                        drives["HDD"]["id"],
                        drives["SSD"]["id"],
                    ],
                }
            ],
        },
    )
    assert _names(edited["fields"][0]["accepts_classes"]) == ["NVMe", "HDD", "SSD"]
    listed = await alice.ok("GET", f"/api/classes/{c['server']['id']}")
    assert _names(listed["fields"][0]["accepts_classes"]) == ["NVMe", "HDD", "SSD"]


async def test_a_class_is_accepted_once_and_must_exist(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _storage(alice)
    ssd = c["drives"]["SSD"]["id"]
    twice = {
        "name": "Desk",
        "fields": [{"name": "Drives", "type": "item", "accepts_class_ids": [ssd, ssd]}],
    }
    status, _, _ = await alice.call("POST", "/api/classes", twice)
    assert status == 422
    gone = await alice.ok("POST", "/api/classes", {"name": "Floppy"})
    await alice.ok("DELETE", f"/api/classes/{gone['id']}")
    status, body, _ = await alice.call(
        "POST",
        "/api/classes",
        {
            "name": "Desk",
            "fields": [{"name": "Drives", "type": "item", "accepts_class_ids": [ssd, gone["id"]]}],
        },
    )
    assert status == 404 and body["detail"]["code"] == "class.accepts_class_not_found"


async def test_a_thing_of_any_accepted_class_fits_and_another_is_flagged(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _storage(alice)
    drives, storage = c["drives"], c["storage"]["id"]
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    hdd = await alice.thing(
        "WD Red", parent_id=server["id"], slot_field_id=storage, class_ids=[drives["HDD"]["id"]]
    )
    nvme = await alice.thing(
        "990 Pro", parent_id=server["id"], slot_field_id=storage, class_ids=[drives["NVMe"]["id"]]
    )
    assert hdd["slot"]["off_class"] is False
    assert _names(hdd["slot"]["accepts_classes"]) == ["SSD", "HDD"]
    assert nvme["slot"]["off_class"] is True
    page = await alice.ok("GET", f"/api/things/{server['id']}")
    (block,) = [cls for cls in page["applied_classes"] if cls["name"] == "Server"]
    slot = block["fields"][0]["slot"]
    assert _names(slot["accepts_classes"]) == ["SSD", "HDD"]
    assert slot["off_class_ids"] == [nvme["id"]]


async def test_the_fill_offers_things_of_every_accepted_class_first(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _storage(alice)
    drives, storage = c["drives"], c["storage"]["id"]
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    await alice.thing("Crucial MX500", class_ids=[drives["SSD"]["id"]])
    await alice.thing("WD Red", class_ids=[drives["HDD"]["id"]])
    await alice.thing("990 Pro", class_ids=[drives["NVMe"]["id"]])
    await alice.thing("Cable")

    found = await alice.ok("GET", f"/api/things/{server['id']}/slots/{storage}/candidates")
    assert _names(found["accepts_classes"]) == ["SSD", "HDD"]
    assert [x["thing"]["name"] for x in found["accepted"]] == ["Crucial MX500", "WD Red"]
    # The others still go in (accepts is a hint): offered after them.
    assert [x["thing"]["name"] for x in found["others"]] == ["990 Pro", "Cable"]


async def test_deleting_an_accepted_class_leaves_the_others(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _storage(alice)
    await alice.ok("DELETE", f"/api/classes/{c['drives']['SSD']['id']}")
    server = await alice.ok("GET", f"/api/classes/{c['server']['id']}")
    assert _names(server["fields"][0]["accepts_classes"]) == ["HDD"]
    await alice.ok("DELETE", f"/api/classes/{c['drives']['HDD']['id']}")
    server = await alice.ok("GET", f"/api/classes/{c['server']['id']}")
    # Asking for none, it takes anything.
    assert server["fields"][0]["accepts_classes"] == []


@pytest.mark.parametrize(
    ("accepts", "expected"),
    [
        # An export written before slots took a list names one class.
        ("c2", ["SSD"]),
        (["c3", "c2", "c3", "c404"], ["HDD", "SSD"]),
    ],
)
async def test_an_import_reads_one_accepted_class_or_a_list(
    api_database, storage, accepts, expected
) -> None:
    bob = await member(api_database, "bob")
    classes = [
        {
            "id": "c1",
            "name": "Server",
            "fields": [{"id": "f1", "name": "Storage", "type": "item", "accepts": accepts}],
        },
        {"id": "c2", "name": "SSD"},
        {"id": "c3", "name": "HDD"},
    ]
    done = await import_own(api_database, bob, own_zip([], classes=classes))
    assert done["result"]["classes_created"] == 3
    listed = await bob.ok("GET", "/api/classes")
    (server,) = [cls for cls in listed["items"] if cls["name"] == "Server"]
    assert _names(server["fields"][0]["accepts_classes"]) == expected


async def test_an_export_writes_the_list_and_reads_back(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    c = await _storage(alice)
    await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    export = await fetch_export(alice)
    server = export.class_named("Server")
    names = {cls["id"]: cls["name"] for cls in export.document["classes"]}
    assert [names[ref] for ref in server["fields"][0]["accepts"]] == ["SSD", "HDD"]

    await import_own(api_database, bob, export.raw)
    listed = await bob.ok("GET", "/api/classes")
    (imported,) = [cls for cls in listed["items"] if cls["name"] == "Server"]
    assert _names(imported["fields"][0]["accepts_classes"]) == ["SSD", "HDD"]
