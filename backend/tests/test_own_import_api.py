"""Importing Thinginator's own export, as an owner sees it through the API.

The round trips export from one member's workspace and import into another's.
The rest are hand-made archives: what a person, or an attacker, could upload.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its
own PostgreSQL database, with its own file store and archive directory.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from db.models import Thing, ThingClass, ThingImport, WorkspaceMembership
from tests.app_http import app_request_raw
from tests.export_support import (
    events_of,
    fetch_export,
    import_own,
    own_zip,
    things_by_name,
    upload_own,
)
from tests.files_support import PDF, image_bytes
from tests.homebox_support import run_queued_import
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _full_workspace(alice: Member) -> dict:
    memory = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Модуль пам'яті",
            "description": "Планка",
            "fields": [{"name": "Обсяг", "type": "number", "unit": "GB"}],
        },
    )
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Сервер",
            "fields": [
                {
                    "name": "RAM",
                    "type": "item",
                    "min": 1,
                    "max": 8,
                    "accepts_class_ids": [memory["id"]],
                },
                {"name": "Hostname", "type": "text", "required": True},
            ],
        },
    )
    details = await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {"hidden_fields": ["model"], "fields": [{"name": "Прошивка", "type": "text"}]},
    )
    rack = await alice.thing("Стійка в гаражі", is_place=True, asset_id=11)
    machine = await alice.thing(
        "Сервер «eva-02»",
        parent_id=rack["id"],
        manufacturer="Supermicro",
        model="AS-1115",
        serial_number="SN-1",
        quantity=2,
        price="1499.50",
        currency="UAH",
        vendor="Магазин",
        purchased_at="2024-03-01",
        warranty_until="2027-03-01",
        notes="Перший рядок\nДругий рядок",
        tags=["Залізо", "Rack"],
        asset_id=12,
        field_values=[{"field_id": details["custom_fields"][0]["id"], "value": "2.10"}],
    )
    await alice.ok("POST", f"/api/things/{machine['id']}/classes", {"class_id": server["id"]})
    hostname = next(item for item in server["fields"] if item["name"] == "Hostname")
    ram = next(item for item in server["fields"] if item["name"] == "RAM")
    await alice.ok(
        "PATCH",
        f"/api/things/{machine['id']}",
        {"field_values": [{"field_id": hostname["id"], "value": "eva-02"}]},
    )
    await alice.ok("PUT", f"/api/things/{machine['id']}/slots/{ram['id']}", {"min": 1, "max": 4})
    stick = await alice.thing(
        "DDR5 32 GB", parent_id=machine["id"], slot_field_id=ram["id"], asset_id=13
    )
    await alice.ok("POST", f"/api/things/{stick['id']}/classes", {"class_id": memory["id"]})
    await alice.ok(
        "PATCH",
        f"/api/things/{stick['id']}",
        {"field_values": [{"field_id": memory["fields"][0]["id"], "value": "32"}]},
    )
    jacket = await alice.thing("Куртка", status="gone")
    await alice.ok("DELETE", f"/api/things/{jacket['id']}/builtin/purchase")
    return {"rack": rack, "machine": machine, "stick": stick, "jacket": jacket}


async def test_a_round_trip_brings_everything_into_a_second_workspace(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    parts = await _full_workspace(alice)
    machine = parts["machine"]["id"]
    first, second = image_bytes("red"), image_bytes("blue", fmt="JPEG")
    await alice.upload(f"/api/things/{machine}/photos", first, "перше.png")
    _status, two = await alice.upload(f"/api/things/{machine}/photos", second, "друге.jpg")
    await alice.ok("POST", f"/api/things/{machine}/photos/{two['id']}/cover")
    await alice.upload(f"/api/things/{machine}/documents", PDF, "Гарантія.pdf", kind="warranty")
    await alice.upload(f"/api/things/{machine}/documents", PDF, "Без виду.pdf")
    before = await things_by_name(alice)
    history_before = await events_of(alice, before["Сервер «eva-02»"])

    data = (await fetch_export(alice)).raw
    status, preview = await upload_own(bob, data, "gift.zip")
    assert status == 201, preview
    assert preview["source"] == "thinginator"
    assert preview["preview"]["counts"]["places"] == 1
    assert preview["preview"]["counts"]["things"] == 3
    assert preview["preview"]["counts"]["photos"] == 2
    assert preview["preview"]["counts"]["documents"] == 2
    assert preview["preview"]["counts"]["history"] > 4
    assert sorted(
        (row["exported_name"], row["name"], row["matched"]) for row in preview["preview"]["classes"]
    ) == [("Модуль пам'яті", "Модуль пам'яті", False), ("Сервер", "Сервер", False)]
    # Nothing is there until the owner starts it.
    assert (await bob.ok("GET", "/api/things"))["items"] == []
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done", done
    assert done["preview"]["warnings"] == [] and done["result"]["warnings"] == []
    assert done["preview"]["custom_fields"] == 0 and done["preview"]["skipped_thumbnails"] == 0
    assert done["result"]["classes_created"] == 2
    assert done["result"]["files_skipped"] == 0
    assert done["result"]["places"] == 1 and done["result"]["things"] == 3
    assert done["result"]["photos"] == 2 and done["result"]["documents"] == 2
    assert done["result"]["history"] == preview["preview"]["counts"]["history"]
    assert done["result"]["stored_bytes"] > len(first) + len(second) + len(PDF)

    after = await things_by_name(bob)
    assert sorted(after) == sorted(before)
    for name, old in before.items():
        new = after[name]
        for key in (
            "notes",
            "is_place",
            "status",
            "quantity",
            "manufacturer",
            "model",
            "serial_number",
            "purchased_at",
            "price",
            "currency",
            "vendor",
            "warranty_until",
            "asset_id",
            "details_shown",
            "purchase_shown",
        ):
            assert new[key] == old[key], (name, key)
        assert new["tags"] == old["tags"]
        assert [step["name"] for step in new["path"]] == [step["name"] for step in old["path"]]
        assert new["created_at"] == old["created_at"]
        assert new["id"] != old["id"]

    server = after["Сервер «eva-02»"]
    block = next(item for item in server["applied_classes"] if item["name"] == "Сервер")
    values = {item["name"]: item for item in block["fields"]}
    assert values["Hostname"]["value"] == "eva-02" and values["Hostname"]["required"] is True
    # The slot keeps its Thing and this Thing's own limit.
    assert values["RAM"]["slot"]["max"] == 4
    assert values["RAM"]["slot"]["count"] == 1 and values["RAM"]["slot"]["overridden"] is True
    stick = after["DDR5 32 GB"]
    assert stick["slot"]["field_name"] == "RAM"
    assert stick["applied_classes"][0]["fields"][0]["value"] == "32"
    assert stick["applied_classes"][0]["fields"][0]["unit"] == "GB"
    # Built-in fields: the custom one with its value, this workspace's first change.
    assert any(
        item["name"] == "Прошивка" and item["value"] == "2.10"
        for item in server["builtin_fields"]["details"]
    )
    assert server["hidden_fields"] == ["model"]
    assert server["model"] == "AS-1115"
    classes = {row["name"]: row for row in (await bob.ok("GET", "/api/classes"))["items"]}
    assert classes["Модуль пам'яті"]["description"] == "Планка"
    ram = next(item for item in classes["Сервер"]["fields"] if item["name"] == "RAM")
    assert ram["accepts_classes"][0]["id"] == classes["Модуль пам'яті"]["id"]
    assert (ram["min"], ram["max"]) == (1, 8)

    # Photos in their order, the bytes untouched; a thumbnail made here.
    listed = (await bob.ok("GET", f"/api/things/{server['id']}/photos"))["items"]
    assert [photo["name"] for photo in listed] == ["друге.jpg", "перше.png"]
    assert listed[0]["is_cover"] is True
    for photo, data_expected in zip(listed, (second, first), strict=True):
        status, _headers, got = await bob.download(
            f"/api/things/{server['id']}/photos/{photo['id']}/original"
        )
        assert status == 200 and got == data_expected
        status, _headers, thumb = await bob.download(
            f"/api/things/{server['id']}/photos/{photo['id']}/thumbnail"
        )
        assert status == 200 and thumb[:4] == b"RIFF"
    documents = (await bob.ok("GET", f"/api/things/{server['id']}/documents"))["items"]
    assert {row["name"]: row["kind"] for row in documents} == {
        "Гарантія.pdf": "warranty",
        "Без виду.pdf": None,
    }
    document = next(row for row in documents if row["kind"] == "warranty")
    status, _headers, got = await bob.download(
        f"/api/things/{server['id']}/documents/{document['id']}/file"
    )
    assert status == 200 and hashlib.sha256(got).digest() == hashlib.sha256(PDF).digest()

    # History as it was, one "imported" on top.
    history_after = await events_of(bob, server)
    assert history_after[0]["event_type"] == "imported"
    assert history_after[0]["payload"]["source"] == "thinginator"
    kept = history_after[1:]
    assert [row["event_type"] for row in kept] == [row["event_type"] for row in history_before]
    assert [row["created_at"] for row in kept] == [row["created_at"] for row in history_before]


async def test_the_same_export_again_adds_nothing(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await _full_workspace(alice)
    data = (await fetch_export(alice)).raw
    await import_own(api_database, bob, data)
    count = len((await bob.ok("GET", "/api/things", limit=200))["items"])
    classes = len((await bob.ok("GET", "/api/classes"))["items"])

    status, again = await upload_own(bob, data)

    assert status == 201
    assert again["preview"]["already_imported"] == count
    assert again["preview"]["counts"]["things"] == 0
    assert all(row["matched"] for row in again["preview"]["classes"])
    assert again["preview"]["counts"]["history"] == 0
    await bob.ok("POST", f"/api/imports/{again['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{again['id']}")
    assert done["status"] == "done"
    assert done["result"]["already_imported"] == count
    assert len((await bob.ok("GET", "/api/things", limit=200))["items"]) == count
    assert len((await bob.ok("GET", "/api/classes"))["items"]) == classes


async def test_one_thing_with_its_contents_moves_into_a_chosen_place(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    parts = await _full_workspace(alice)
    export = await fetch_export(alice, f"/api/things/{parts['machine']['id']}/export")
    shed = await bob.thing("Сарай", is_place=True)

    done = await import_own(api_database, bob, export.raw, destination_id=shed["id"])

    assert done["destination_id"] == shed["id"]
    assert done["result"]["warnings"] == []
    after = await things_by_name(bob)
    assert sorted(after) == ["DDR5 32 GB", "Сарай", "Сервер «eva-02»"]
    assert [step["name"] for step in after["Сервер «eva-02»"]["path"]] == ["Сарай"]
    assert [step["name"] for step in after["DDR5 32 GB"]["path"]] == ["Сарай", "Сервер «eva-02»"]
    assert after["DDR5 32 GB"]["slot"]["field_name"] == "RAM"


async def test_a_destination_must_be_in_this_workspace(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    theirs = await alice.thing("Alice's shelf", is_place=True)
    status, preview = await upload_own(bob, own_zip([{"id": "t1", "name": "Lamp"}]))
    assert status == 201

    status, body, _ = await bob.call(
        "POST", f"/api/imports/{preview['id']}/start", {"destination_id": theirs["id"]}
    )

    assert status == 404
    assert body["detail"]["code"] == "thing.parent_not_found"


async def test_a_destination_deleted_meanwhile_leaves_them_at_the_top(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    shed = await bob.thing("Сарай", is_place=True)
    status, preview = await upload_own(
        bob, own_zip([{"id": "t1", "name": "Lamp"}, {"id": "t2", "name": "Table"}])
    )
    assert status == 201
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {"destination_id": shed["id"]})
    await bob.ok("DELETE", f"/api/things/{shed['id']}")

    assert await run_queued_import(api_database)

    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    # Said once, however many Things it would have held.
    assert [item["code"] for item in done["result"]["warnings"]] == ["destination_gone"]
    assert (await things_by_name(bob))["Lamp"]["parent_id"] is None


async def test_a_class_of_a_name_here_is_that_class_whatever_its_fields(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await _full_workspace(alice)
    # Same name, the RAM slot a text here: Bob's class, its Hostname added, the
    # RAM slot (with its Thing and limit) kept apart in Imported extras.
    server = await bob.ok(
        "POST", "/api/classes", {"name": "сервер", "fields": [{"name": "RAM", "type": "text"}]}
    )
    same = await bob.ok(
        "POST",
        "/api/classes",
        {"name": "МОДУЛЬ ПАМ'ЯТІ", "fields": [{"name": "обсяг", "type": "number", "unit": "GB"}]},
    )
    data = (await fetch_export(alice)).raw

    status, preview = await upload_own(bob, data)

    assert status == 201
    plan = {row["exported_name"]: row for row in preview["preview"]["classes"]}
    assert plan["Сервер"] == {"exported_name": "Сервер", "name": "сервер", "matched": True}
    assert plan["Модуль пам'яті"]["matched"] is True
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["result"]["classes_created"] == 1 and done["result"]["classes_matched"] == 2

    after = await things_by_name(bob)
    machine = {item["name"]: item for item in after["Сервер «eva-02»"]["applied_classes"]}
    assert machine["сервер"]["id"] == server["id"]
    values = {item["name"]: item for item in machine["сервер"]["fields"]}
    assert values["Hostname"]["value"] == "eva-02" and values["RAM"]["value"] is None
    slot = machine["Imported extras"]["fields"][0]
    assert slot["name"] == "сервер · RAM"
    assert slot["slot"]["max"] == 4 and slot["slot"]["count"] == 1
    assert after["DDR5 32 GB"]["slot"]["field_name"] == "сервер · RAM"
    assert after["DDR5 32 GB"]["applied_classes"][0]["id"] == same["id"]
    assert after["DDR5 32 GB"]["applied_classes"][0]["fields"][0]["value"] == "32"

    # A second import of another export of the same classes makes no class.
    again = (await fetch_export(alice)).raw
    done = await import_own(api_database, bob, again)
    assert done["result"]["classes_created"] == 0


async def test_a_built_in_field_taken_with_another_type_gets_its_own(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    fields = await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {"hidden_fields": [], "fields": [{"name": "Вага", "type": "number", "unit": "kg"}]},
    )
    await alice.thing(
        "Гиря", field_values=[{"field_id": fields["custom_fields"][0]["id"], "value": "16"}]
    )
    await bob.edit_class_ok(
        "/api/classes/builtin/details",
        {"hidden_fields": ["serial_number"], "fields": [{"name": "Вага", "type": "text"}]},
    )

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    thing = (await things_by_name(bob))["Гиря"]
    named = {item["name"]: item for item in thing["builtin_fields"]["details"]}
    assert named["Вага (2)"]["value"] == "16" and named["Вага"]["value"] is None
    # Bob's own hidden fields stay as Bob set them.
    assert thing["hidden_fields"] == ["serial_number"]


async def test_taken_asset_ids_get_the_next_free_numbers(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.thing("Ліхтар", asset_id=5)
    await alice.thing("Чайник", asset_id=6)
    await bob.thing("Bob's own", asset_id=5)

    status, preview = await upload_own(bob, (await fetch_export(alice)).raw)
    assert status == 201
    assert preview["preview"]["asset_id_conflicts"] == 1
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")

    assert done["result"]["renumbered"] == 1
    after = await things_by_name(bob)
    assert after["Bob's own"]["asset_id"] == 5
    assert after["Чайник"]["asset_id"] == 6
    assert after["Ліхтар"]["asset_id"] == 7
    entry = (await events_of(bob, after["Ліхтар"]))[0]
    assert entry["payload"] == {"source": "thinginator", "asset_id": 7, "from_asset_id": 5}
    kept = (await events_of(bob, after["Чайник"]))[0]
    assert kept["payload"] == {"source": "thinginator", "asset_id": 6, "from_asset_id": None}


async def test_a_things_old_number_survives_another_export(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    await alice.thing("Ліхтар", asset_id=5)
    await bob.thing("Bob's own", asset_id=5)
    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    export = await fetch_export(
        bob, f"/api/things/{(await things_by_name(bob))['Ліхтар']['id']}/export"
    )
    await import_own(api_database, carol, export.raw)

    rows = await events_of(carol, (await things_by_name(carol))["Ліхтар"])
    # Newest first: the import into Carol's, then the one into Bob's.
    assert [row["payload"].get("from_asset_id") for row in rows[:2]] == [None, 5]


async def test_run_tags_join_their_own(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    data = own_zip([{"id": "t1", "name": "Lamp", "tags": ["свої"]}])

    await import_own(api_database, bob, data, tags=["подарунок"])

    assert (await things_by_name(bob))["Lamp"]["tags"] == ["подарунок", "свої"]


@pytest.mark.parametrize("version", [5, 10**400])
async def test_a_newer_format_is_refused_with_a_clear_message(
    api_database, storage, version
) -> None:
    bob = await member(api_database, "bob")
    data = own_zip([{"id": "t1", "name": "x"}], manifest={"version": 0})
    # Written by hand: json.dumps above takes any number, this keeps it exact.
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w") as new:
        manifest = json.loads(old.read("manifest.json"))
        manifest["version"] = version
        new.writestr("manifest.json", json.dumps(manifest))
        new.writestr("things.json", old.read("things.json"))

    status, body = await upload_own(bob, out.getvalue())

    assert status == 422
    assert body["detail"]["code"] == "import.unsupported_version"
    assert "newer Thinginator" in body["detail"]["message"]
    assert body["detail"]["params"] == {"version": min(version, 2**31 - 1), "supported_version": 4}


@pytest.mark.parametrize(
    "manifest",
    [
        {"format": "something-else"},
        {"version": 0},
        {"version": "1"},
        {"version": True},
        {"export_id": "not-a-uuid"},
        {"export_id": ["list"]},
    ],
)
async def test_what_is_not_this_format_is_refused(api_database, storage, manifest) -> None:
    bob = await member(api_database, "bob")

    status, body = await upload_own(bob, own_zip([], manifest=manifest))

    assert status == 422
    assert body["detail"]["code"] == "import.invalid_archive"
    assert "not a Thinginator export" in body["detail"]["message"]
    # Its archive does not stay.
    assert (await bob.ok("GET", "/api/imports"))["items"] == []


@pytest.mark.parametrize("body", [b"not a zip", b""])
async def test_a_file_that_is_no_zip_is_refused(api_database, storage, body) -> None:
    bob = await member(api_database, "bob")

    status, answer = await upload_own(bob, body)

    assert status == 422
    assert answer["detail"]["code"] == "import.invalid_archive"


async def test_a_homebox_zip_is_not_taken_for_this_format(api_database, storage) -> None:
    from tests.homebox_support import entity, homebox_zip

    bob = await member(api_database, "bob")

    status, body = await upload_own(bob, homebox_zip([entity("Lamp")]))

    assert status == 422
    assert "not a Thinginator export" in body["detail"]["message"]


async def test_only_owners_import(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    me = await bob.ok("GET", "/api/auth/me")
    workspace = (await alice.ok("GET", "/api/auth/me"))["workspaces"][0]["id"]
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(workspace_id=UUID(workspace), user_id=UUID(me["id"]), role="editor")
        )
        await db.commit()

    status, _headers, _body = await app_request_raw(
        "POST",
        "/api/imports/thinginator",
        body=own_zip([]),
        content_type="application/zip",
        headers={"authorization": f"Bearer {bob.token}", "x-workspace-id": workspace},
        client_host=bob.host,
    )

    assert status == 403


def _deep(levels: int) -> dict:
    value: dict = {}
    for _ in range(levels):
        value = {"a": value}
    return value


async def test_a_hostile_export_is_made_to_fit_and_stays_editable(api_database, storage) -> None:
    """One archive with every trouble the checklist knows: the import ends, the
    Things it made can be saved back as they are, and nothing else moved."""

    bob = await member(api_database, "bob")
    bad = "кla\x00ss\ud800"
    png = image_bytes()
    things = [
        # Ids that are not ids: left out, without a TypeError.
        {"id": ["t1"], "name": "list id"},
        {"id": {"a": 1}, "name": "object id"},
        {"id": 5, "name": "number id"},
        {"id": "../../etc", "name": "path id"},
        "not an object",
        {
            "id": "t1",
            "parent": ["t2"],
            "name": "line\none\x00" + "і" * 400 + "\ud800",
            "notes": "n" * 30_000 + "\x00\ud800",
            "status": "stolen",
            "quantity": 10**400,
            "manufacturer": "m" * 500,
            "model": ["list"],
            "serial_number": "a\tb",
            "purchased_at": "not a date",
            "warranty_until": "0001-01-01",
            "price": "1e40",
            "currency": "eur",
            "vendor": {"a": 1},
            "asset_id": 10**400,
            "created_at": "9999-12-31T23:59:59-23:59",
            "tags": ["t" * 200, "\x00", 5, *[f"tag {n}" for n in range(60)]],
            "classes": ["c1", "c1", "no such class", ["c1"], 7],
            "values": [
                {"field": "f2", "text": "x\ny" * 1000},
                {"field": "f2", "text": "again"},
                {"field": "f1", "text": "item field has no value"},
                {"field": "f3", "number": "not a number"},
                {"field": "no such field", "text": "x"},
                {"field": ["f2"], "text": "x"},
            ],
            "slot_limits": [
                {"field": "f1", "min": 5, "max": 2},
                {"field": "f2", "min": 0, "max": 1},
                {"field": "f1", "min": -1},
            ],
            "photos": [
                {"file": "files/1.png", "name": "ok\x00.png"},
                {"file": "files/1.png", "name": "listed again"},
                {"file": "../../../etc/passwd"},
                {"file": ["files/1.png"]},
                {"file": "files/2.jpg", "name": "not a photo"},
                {"file": "files/99.png", "name": "not in the zip"},
            ],
            "documents": [
                {"file": "files/3.pdf", "name": "doc", "kind": "<script>"},
                {"file": "files/2.jpg", "name": "an executable", "kind": "manual"},
            ],
            "events": [
                {
                    "type": "created",
                    "at": "2020-01-01T00:00:00Z",
                    "payload": {"name": "a\x00\ud800"},
                },
                {"type": "x" * 100, "payload": {}},
                {"type": "DROP TABLE", "payload": {}},
                {"type": "moved", "payload": "not an object"},
                {"type": "moved", "at": "nonsense", "payload": {"from": 5, "to": ["x"]}},
                {"type": "updated", "payload": {"huge": "z" * 100_000}},
                "not an object",
                {"type": "updated", "payload": {"n": 10**400}},
                {"type": "updated", "payload": {"inf": float("inf")}},
                {"type": "updated", "at": "0001-01-01T00:00:00Z", "payload": _deep(5000)},
            ],
        },
        {"id": "t2", "parent": "t3", "name": "loop one"},
        {"id": "t3", "parent": "t2", "name": "loop two"},
        {"id": "t4", "parent": "t99", "name": "orphan", "slot": "f1", "asset_id": 7},
        {"id": "t4", "name": "duplicate id"},
        {"id": "t5", "parent": "t1", "name": "in slot", "slot": "f1", "asset_id": 7},
        {"id": "t6", "parent": "t1", "name": "over the slot's max", "slot": "f1"},
        {"id": "t7", "parent": "t4", "name": "slot of a class its parent lacks", "slot": "f1"},
        {"id": "t8", "name": "", "price": "-5", "quantity": -3},
        {"id": "t9", "name": "no currency", "price": "5", "currency": "nope"},
    ]
    classes = [
        {
            "id": "c1",
            "name": bad + "\nline",
            "description": "d" * 5000,
            "fields": [
                {
                    "id": "f1",
                    "name": "Slot",
                    "type": "item",
                    "min": 500,
                    "max": 1,
                    "accepts": "c404",
                },
                {"id": "f2", "name": "Text", "type": "text", "required": "yes"},
                {"id": "f3", "name": "Number", "type": "number", "unit": "u" * 50},
                {"id": "f1", "name": "same id", "type": "text"},
                {"id": "f4", "name": "text", "type": "text"},
                {"id": "f5", "name": "Odd", "type": "formula"},
                {"id": ["f6"], "name": "list id", "type": "text"},
                "not an object",
            ],
        },
        {"id": "c1", "name": "same class id"},
        {"id": ["c2"], "name": "list id"},
        {"id": "c3", "name": ""},
        {"id": "c4", "name": bad + "\nline"},
        "not an object",
    ]
    builtin = {
        "details": {
            "hidden_fields": ["serial_number", "quantity", "nope", 5],
            "fields": [
                {"id": "b1", "name": "Quantity", "type": "text"},
                {"id": "b2", "name": "Slotty", "type": "item"},
            ],
        },
        "evil": {"fields": [{"id": "b3", "name": "x", "type": "text"}]},
        "purchase": "not an object",
    }
    data = own_zip(
        things,
        classes=classes,
        builtin=builtin,
        files={"files/1.png": png, "files/2.jpg": b"MZ not a photo", "files/3.pdf": PDF},
        extra_entries={"../../evil": b"x", "/abs": b"x", "files/../../x": b"x", "other/1": b"x"},
    )

    status, preview = await upload_own(bob, data)
    assert status == 201, preview
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")

    assert done["status"] == "done", done
    after = await bob.ok("GET", "/api/things", limit=200)
    names = {item["name"] for item in after["items"]}
    assert "list id" not in names and "path id" not in names and "duplicate id" not in names
    assert {"loop one", "loop two", "orphan", "in slot", "over the slot's max"} <= names
    # One with no name is named as a Thing nobody named: by its class's template.
    assert "Untitled thing" in names
    assert next(i for i in after["items"] if i["name"] == "Untitled thing")["name_is_auto"]
    # Every Thing it made can be saved back exactly as the form would send it.
    for item in after["items"]:
        thing = await bob.ok("GET", f"/api/things/{item['id']}")
        status, body, _ = await bob.call(
            "PATCH",
            f"/api/things/{item['id']}",
            {
                "name": thing["name"],
                "notes": thing["notes"],
                "quantity": thing["quantity"],
                "manufacturer": thing["manufacturer"],
                "model": thing["model"],
                "serial_number": thing["serial_number"],
                "vendor": thing["vendor"],
                "tags": thing["tags"],
            },
        )
        assert status == 200, (thing["name"], body)
        # And the history page reads.
        await bob.ok("GET", f"/api/things/{item['id']}/events")
        values = [
            {"field_id": field["id"], "value": field["value"]}
            for block in thing["applied_classes"]
            for field in block["fields"]
            if field["value"] is not None and field["type"] != "item"
        ]
        await bob.ok("PATCH", f"/api/things/{item['id']}", {"field_values": values})
    # So can every class it made.
    for row in (await bob.ok("GET", "/api/classes"))["items"]:
        status, body, _ = await bob.edit_class(
            f"/api/classes/{row['id']}",
            {
                "name": row["name"],
                "description": row["description"],
                "fields": [
                    {
                        "id": field["id"],
                        "name": field["name"],
                        "type": field["type"],
                        "unit": field["unit"],
                        "required": field["required"],
                        "min": field["min"],
                        "max": field["max"],
                    }
                    for field in row["fields"]
                ],
            },
        )
        assert status == 200, (row["name"], body)
    main = next(item for item in after["items"] if item["name"].startswith("line one"))
    thing = await bob.ok("GET", f"/api/things/{main['id']}")
    assert thing["status"] == "owned" and thing["quantity"] == 1_000_000
    assert thing["currency"] is None and thing["price"] is None and len(thing["tags"]) == 32
    block = thing["applied_classes"][0]
    assert "\n" not in block["name"] and "\x00" not in block["name"]
    slot = next(item for item in block["fields"] if item["type"] == "item")
    # One Thing, the first: the class's max is 1, min left at what fits it.
    assert slot["slot"]["count"] == 1 and slot["slot"]["max"] == 1
    assert (await things_by_name(bob))["in slot"]["slot"]["field_name"] == "Slot"
    assert (await things_by_name(bob))["over the slot's max"]["slot"] is None
    assert (await things_by_name(bob))["slot of a class its parent lacks"]["slot"] is None
    photos = (await bob.ok("GET", f"/api/things/{main['id']}/photos"))["items"]
    assert [photo["name"] for photo in photos] == ["ok.png"]
    documents = (await bob.ok("GET", f"/api/things/{main['id']}/documents"))["items"]
    assert [(row["name"], row["kind"]) for row in documents] == [("doc", "other")]
    assert done["result"]["files_skipped"] == 1
    names_on_disk = [path.name for path in storage["store"].root.rglob("*") if path.is_file()]
    assert not [name for name in names_on_disk if "evil" in name or name == "passwd"]
    # A second Thing with asset id 7 had to take the next one.
    assert (await things_by_name(bob))["in slot"]["asset_id"] != 7 or (await things_by_name(bob))[
        "orphan"
    ]["asset_id"] != 7
    # Warnings name what was left out, each with a count.
    codes = {item["code"] for item in done["preview"]["warnings"]}
    assert {"thing_left_out", "class_left_out", "field_left_out", "event_left_out"} <= codes


async def test_a_value_in_a_hidden_block_shows_the_block(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Priced",
                "price": "5",
                "currency": "UAH",
                "purchase_shown": False,
            },
            {"id": "t2", "name": "Hidden empty", "purchase_shown": False, "details_shown": False},
        ]
    )

    await import_own(api_database, bob, data)

    after = await things_by_name(bob)
    assert after["Priced"]["purchase_shown"] is True
    assert after["Hidden empty"]["purchase_shown"] is False
    assert after["Hidden empty"]["details_shown"] is False


async def test_a_deep_or_huge_json_is_refused_not_a_crash(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    deep = "[" * 200_000 + "]" * 200_000
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(
            "manifest.json",
            json.dumps({"format": "thinginator-export", "version": 1, "export_id": str(uuid4())}),
        )
        archive.writestr("things.json", deep)

    status, body = await upload_own(bob, out.getvalue())
    assert status == 413
    assert body["detail"]["code"] == "import.export_too_complex"

    storage["limits"]["max_json_containers"] = 10**7
    status, body = await upload_own(bob, out.getvalue())
    assert status == 422
    assert body["detail"]["code"] == "import.invalid_archive"

    storage["limits"]["max_json_containers"] = 100_000
    storage["limits"]["max_things"] = 1
    data = own_zip([{"id": "t1", "name": "a"}, {"id": "t2", "name": "b"}])
    status, body = await upload_own(bob, data)
    assert status == 413
    assert body["detail"]["code"] == "import.export_too_complex"


async def test_entries_are_counted_before_anything_is_indexed(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    storage["limits"]["max_entries"] = 3
    data = own_zip(
        [{"id": "t1", "name": "a"}],
        files={f"files/{n}.png": b"x" for n in range(1, 5)},
    )

    status, body = await upload_own(bob, data)

    assert status == 413
    assert body["detail"]["code"] == "import.archive_too_large"


async def test_a_stopped_run_carries_on_without_making_anything_twice(
    api_database, storage, monkeypatch
) -> None:
    from app.application.imports import own_commit

    bob = await member(api_database, "bob")
    alice = await member(api_database, "alice")
    await _full_workspace(alice)
    status, preview = await upload_own(bob, (await fetch_export(alice)).raw)
    assert status == 201
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    original = own_commit.add_thing
    calls = {"n": 0}

    async def stops_after_two(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] > 2:
            raise OSError("the disk went away")
        return await original(*args, **kwargs)

    from dataclasses import replace

    from app.application.imports import sources

    monkeypatch.setitem(
        sources.SOURCES,
        "thinginator",
        replace(sources.SOURCES["thinginator"], add_thing=stops_after_two),
    )
    assert await run_queued_import(api_database)
    monkeypatch.undo()
    stopped = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert stopped["status"] == "failed" and stopped["done"] == 2
    classes_after_first = len((await bob.ok("GET", "/api/classes"))["items"])

    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)

    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    things = (await bob.ok("GET", "/api/things", limit=200))["items"]
    assert sorted(item["name"] for item in things) == sorted(
        ["Стійка в гаражі", "Сервер «eva-02»", "DDR5 32 GB", "Куртка"]
    )
    assert len((await bob.ok("GET", "/api/classes"))["items"]) == classes_after_first
    async with api_database.session_factory() as db:
        rows = list(
            (
                await db.execute(select(Thing.import_ref).where(Thing.import_ref.is_not(None)))
            ).scalars()
        )
    assert len(rows) == 4 == len(set(rows))


async def _stopped_after(api_database, owner, preview: dict, things: int, monkeypatch) -> dict:
    """Start it and let the run fall over once it has added ``things``."""

    from dataclasses import replace

    from app.application.imports import own_commit, sources

    calls = {"n": 0}

    async def stops(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] > things:
            raise OSError("the disk went away")
        return await own_commit.add_thing(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setitem(
            sources.SOURCES,
            "thinginator",
            replace(sources.SOURCES["thinginator"], add_thing=stops),
        )
        assert await run_queued_import(api_database)
    return await owner.ok("GET", f"/api/imports/{preview['id']}")


async def test_classes_a_run_made_before_it_stopped_stay_counted_as_made(
    api_database, storage, monkeypatch
) -> None:
    bob = await member(api_database, "bob")
    classes = [{"id": "c1", "name": "Клас"}, {"id": "c2", "name": "Інший"}]
    status, preview = await upload_own(
        bob, own_zip([{"id": "t1", "name": "Lamp", "classes": ["c1"]}], classes=classes)
    )
    assert status == 201
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    stopped = await _stopped_after(api_database, bob, preview, 0, monkeypatch)
    assert stopped["status"] == "failed" and stopped["done"] == 0

    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)

    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert (done["result"]["classes_created"], done["result"]["classes_matched"]) == (2, 0)


async def test_a_stopped_run_keeps_its_destination(api_database, storage, monkeypatch) -> None:
    bob = await member(api_database, "bob")
    shed = await bob.thing("Сарай", is_place=True)
    garage = await bob.thing("Гараж", is_place=True)
    things = [{"id": "t1", "name": "Lamp"}, {"id": "t2", "name": "Table"}]
    status, preview = await upload_own(bob, own_zip(things))
    assert status == 201
    await bob.ok(
        "POST",
        f"/api/imports/{preview['id']}/start",
        {"destination_id": shed["id"], "currency": "UAH", "tags": ["свої"]},
    )
    stopped = await _stopped_after(api_database, bob, preview, 1, monkeypatch)
    assert stopped["status"] == "failed" and stopped["done"] == 1

    status, body, _ = await bob.call(
        "POST", f"/api/imports/{preview['id']}/start", {"destination_id": garage["id"]}
    )
    assert status == 409
    assert body["detail"]["code"] == "import.run_settings_fixed"
    assert "destination" in body["detail"]["message"]
    assert body["detail"]["params"] == {
        "currency": "UAH",
        "tags": "свої",
        "destination_id": shed["id"],
    }

    # The same one, or none: carries on to where it was going.
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {"destination_id": shed["id"]})
    assert await run_queued_import(api_database)
    after = await things_by_name(bob)
    assert after["Lamp"]["parent_id"] == after["Table"]["parent_id"] == shed["id"]


async def test_a_stopped_run_started_with_no_destination_keeps_the_one_it_had(
    api_database, storage, monkeypatch
) -> None:
    bob = await member(api_database, "bob")
    shed = await bob.thing("Сарай", is_place=True)
    things = [{"id": "t1", "name": "Lamp"}, {"id": "t2", "name": "Table"}]
    status, preview = await upload_own(bob, own_zip(things))
    assert status == 201
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {"destination_id": shed["id"]})
    await _stopped_after(api_database, bob, preview, 1, monkeypatch)

    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)

    assert (await things_by_name(bob))["Table"]["parent_id"] == shed["id"]


async def test_a_run_that_lost_its_lease_before_its_first_thing_makes_no_classes(
    api_database, storage, monkeypatch
) -> None:
    from app.application.imports import run_state

    bob = await member(api_database, "bob")
    classes = [{"id": "c1", "name": "Клас"}]
    status, preview = await upload_own(
        bob, own_zip([{"id": "t1", "name": "Lamp"}], classes=classes)
    )
    assert status == 201
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})

    async def lost(_db, _lease):
        return None

    with monkeypatch.context() as patch:
        patch.setattr(run_state.QUEUE, "extend", lost)
        assert await run_queued_import(api_database)

    assert (await bob.ok("GET", "/api/classes"))["items"] == []
    assert (await bob.ok("GET", "/api/things"))["items"] == []


async def test_what_an_import_makes_is_recorded_as_made_by_who_uploaded_it(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    me = await bob.ok("GET", "/api/auth/me")
    classes = [{"id": "c1", "name": "Клас"}]

    await import_own(api_database, bob, own_zip([], classes=classes))

    async with api_database.session_factory() as db:
        row = (await db.execute(select(ThingClass))).scalars().one()
    assert row.created_by_id == UUID(me["id"])


async def test_an_import_lands_only_in_the_uploaders_workspace(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await import_own(api_database, bob, own_zip([{"id": "t1", "name": "Lamp"}]))

    assert (await alice.ok("GET", "/api/things"))["items"] == []
    async with api_database.session_factory() as db:
        job = (await db.execute(select(ThingImport))).scalars().one()
        klasses = list((await db.execute(select(ThingClass))).scalars())
    assert job.status == "done" and klasses == []
