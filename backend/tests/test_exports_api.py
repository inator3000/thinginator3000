"""Exporting Things to a ZIP, as a member sees it through the API.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database, with its own file store.
"""

from __future__ import annotations

import contextlib
import io
import json
import zipfile
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote
from uuid import UUID

import anyio
import pytest
from inator_backend_kit import DiskSpaceGuard
from sqlalchemy import select, text

from app.application.exports import archive as export_archive
from app.application.exports import commands
from app.application.exports.snapshot import ExportedFile, ExportSnapshot, scrubbed
from app.infrastructure.file_store import DiskFileStore, get_file_store
from app.ports.files import Variant
from app.ports.imports import ImportLimits
from app.transport.dependencies import get_import_limits
from db.models import ThingFile, WorkspaceMembership, utc_now
from tests.app_http import app_request_raw
from tests.export_support import fetch_export, import_own, upload_own, warning_counts
from tests.files_support import PDF, image_bytes
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

MiB = 1024 * 1024


class _Stats:
    f_bavail = 10_000 * MiB
    f_frsize = 1


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[DiskFileStore]:
    from app.main import app

    guard = DiskSpaceGuard(tmp_path, 1 * MiB, statvfs=lambda _path: _Stats())
    store = DiskFileStore(tmp_path / "thing-files", guard)
    app.dependency_overrides[get_file_store] = lambda: store
    try:
        yield store
    finally:
        app.dependency_overrides.pop(get_file_store, None)


def _override_limits(**changes) -> None:
    from app.main import app

    limits = {
        "max_bytes": 1024 * MiB,
        "max_entries": 20_000,
        "max_uncompressed_bytes": 4096 * MiB,
        "max_json_bytes": 16 * MiB,
        "max_json_containers": 100_000,
        "max_things": 20_000,
        **changes,
    }
    app.dependency_overrides[get_import_limits] = lambda: ImportLimits(**limits)


@pytest.fixture
def limits() -> Iterator:
    from app.main import app

    try:
        yield _override_limits
    finally:
        app.dependency_overrides.pop(get_import_limits, None)


async def _server_with_parts(alice: Member) -> dict:
    """A rack holding a server with a class, a value and a Thing in a slot."""

    memory = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Модуль пам'яті", "fields": [{"name": "Обсяг", "type": "number", "unit": "GB"}]},
    )
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "description": "A machine in a rack",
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
    rack = await alice.thing("Стійка в гаражі")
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
        asset_id=7,
        status="owned",
    )
    await alice.ok("POST", f"/api/things/{machine['id']}/classes", {"class_id": server["id"]})
    hostname = next(item for item in server["fields"] if item["name"] == "Hostname")
    ram = next(item for item in server["fields"] if item["name"] == "RAM")
    await alice.ok(
        "PATCH",
        f"/api/things/{machine['id']}",
        {"field_values": [{"field_id": hostname["id"], "value": "eva-02"}]},
    )
    stick = await alice.thing("DDR5 32 GB", parent_id=machine["id"], slot_field_id=ram["id"])
    await alice.ok("POST", f"/api/things/{stick['id']}/classes", {"class_id": memory["id"]})
    await alice.ok(
        "PATCH",
        f"/api/things/{stick['id']}",
        {"field_values": [{"field_id": memory["fields"][0]["id"], "value": "32"}]},
    )
    return {"rack": rack, "machine": machine, "stick": stick, "server": server, "ram": ram}


async def test_a_whole_workspace_exports_with_tree_classes_slots_and_values(api_database) -> None:
    alice = await member(api_database, "alice")
    parts = await _server_with_parts(alice)

    export = await fetch_export(alice)

    assert export.manifest["format"] == "thinginator-export"
    assert export.manifest["version"] == 5
    assert export.manifest["default_currency"] == "EUR"
    assert export.manifest["exported_at"] and "app_version" in export.manifest
    assert export.headers["content-type"] == "application/zip"
    assert export.headers["cache-control"] == "private, no-store"
    assert "attachment" in export.headers["content-disposition"]

    rack = export.thing("Стійка в гаражі")
    machine = export.thing("Сервер «eva-02»")
    stick = export.thing("DDR5 32 GB")
    assert "parent" not in rack and "is_place" not in rack
    assert machine["parent"] == rack["id"] and stick["parent"] == machine["id"]
    # Parents first, whatever order they were made in.
    order = [thing["id"] for thing in export.things]
    assert order.index(rack["id"]) < order.index(machine["id"]) < order.index(stick["id"])

    assert machine["manufacturer"] == "Supermicro" and machine["serial_number"] == "SN-1"
    assert machine["model"] == "AS-1115"
    assert datetime.fromisoformat(machine["created_at"]) == datetime.fromisoformat(
        parts["machine"]["created_at"]
    )
    assert machine["quantity"] == 2 and machine["status"] == "owned" and machine["asset_id"] == 7
    assert machine["price"] == "1499.50" and machine["currency"] == "UAH"
    assert machine["vendor"] == "Магазин"
    assert machine["purchased_at"] == "2024-03-01" and machine["warranty_until"] == "2027-03-01"
    assert machine["notes"] == "Перший рядок\nДругий рядок"
    assert sorted(machine["tags"]) == ["Rack", "Залізо"]
    assert machine["details_shown"] is True and machine["purchase_shown"] is True

    server = export.class_named("Server")
    memory = export.class_named("Модуль пам'яті")
    assert server["description"] == "A machine in a rack"
    assert machine["classes"] == [server["id"]] and stick["classes"] == [memory["id"]]
    ram = next(item for item in server["fields"] if item["name"] == "RAM")
    hostname = next(item for item in server["fields"] if item["name"] == "Hostname")
    assert (ram["type"], ram["min"], ram["max"], ram["accepts"]) == ("item", 1, 8, [memory["id"]])
    assert not ram.get("required")
    assert (hostname["type"], hostname["required"]) == ("text", True)
    assert memory["fields"][0]["unit"] == "GB"
    assert stick["slot"] == ram["id"]
    assert machine["values"] == [{"field": hostname["id"], "text": "eva-02"}]
    assert stick["values"] == [{"field": memory["fields"][0]["id"], "number": "32"}]

    assert machine["events"][0]["type"] == "created"
    assert all(event["at"] for event in machine["events"])
    # Its number stays in its history: a label, not a row id.
    assert machine["events"][0]["payload"]["asset_id"] == 7


async def test_an_export_keeps_slot_limits_zero_values_and_what_slots_accept(api_database) -> None:
    alice = await member(api_database, "alice")
    leaf = await alice.ok(
        "POST", "/api/classes", {"name": "Leaf", "fields": [{"name": "Вага", "type": "number"}]}
    )
    mid = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Mid",
            "fields": [{"name": "Leaves", "type": "item", "accepts_class_ids": [leaf["id"]]}],
        },
    )
    top = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Top",
            "fields": [
                {"name": "Mids", "type": "item", "max": 4, "accepts_class_ids": [mid["id"]]}
            ],
        },
    )
    await alice.ok("POST", "/api/classes", {"name": "Unused"})
    slot = top["fields"][0]["id"]
    holder = await alice.thing("Тримач", class_ids=[top["id"]])
    await alice.ok("PUT", f"/api/things/{holder['id']}/slots/{slot}", {"min": 1, "max": 2})
    meter = await alice.ok(
        "POST", "/api/classes", {"name": "Meter", "fields": [{"name": "Вага", "type": "number"}]}
    )
    empty = await alice.thing("Порожня", class_ids=[meter["id"]])
    await alice.ok(
        "PATCH",
        f"/api/things/{empty['id']}",
        {"field_values": [{"field_id": meter["fields"][0]["id"], "value": "0"}]},
    )

    # A part of the workspace: the classes its Things need, no other.
    part = await fetch_export(alice, f"/api/things/{holder['id']}/export")
    assert {item["name"] for item in part.document["classes"]} == {"Top", "Mid", "Leaf"}

    export = await fetch_export(alice)

    names = {item["name"] for item in export.document["classes"]}
    assert names == {"Top", "Mid", "Leaf", "Meter", "Unused"}
    exported_top = export.class_named("Top")
    exported_mid = export.class_named("Mid")
    exported_leaf = export.class_named("Leaf")
    assert exported_top["fields"][0]["accepts"] == [exported_mid["id"]]
    assert exported_mid["fields"][0]["accepts"] == [exported_leaf["id"]]
    assert export.thing("Тримач")["slot_limits"] == [
        {"field": exported_top["fields"][0]["id"], "min": 1, "max": 2}
    ]
    assert export.thing("Порожня")["values"] == [
        {"field": export.class_named("Meter")["fields"][0]["id"], "number": "0"}
    ]


async def test_an_export_lists_things_by_name_and_a_things_classes_in_their_order(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    zulu = await alice.ok("POST", "/api/classes", {"name": "Zulu"})
    alpha = await alice.ok("POST", "/api/classes", {"name": "Alpha"})
    for name in ("Яблуко", "Альфа", "Морква"):
        await alice.thing(name)
    parent = await alice.thing("Батько")
    for name in ("Друга", "Третя", "Перша"):
        await alice.thing(name, parent_id=parent["id"])
    both = await alice.thing("Обидва", class_ids=[zulu["id"], alpha["id"]])

    export = await fetch_export(alice)

    names = [thing["name"] for thing in export.things]
    roots = [thing["name"] for thing in export.things if "parent" not in thing]
    assert roots == ["Альфа", "Батько", "Морква", "Обидва", "Яблуко"]
    start = names.index("Батько")
    assert names[start + 1 : start + 4] == ["Друга", "Перша", "Третя"]
    assert export.thing(both["name"])["classes"] == [
        export.class_named("Zulu")["id"],
        export.class_named("Alpha")["id"],
    ]


async def test_the_manifest_names_the_workspaces_currency_and_the_apps_version(
    api_database,
) -> None:
    from app.main import app

    alice = await member(api_database, "alice")
    await alice.ok("PUT", "/api/settings", {"default_currency": "UAH"})

    export = await fetch_export(alice)

    assert export.manifest["default_currency"] == "UAH"
    assert export.manifest["app_version"] == app.version


async def test_two_exports_of_one_workspace_are_two_exports(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Одна")

    first = await fetch_export(alice)
    second = await fetch_export(alice)

    assert UUID(first.manifest["export_id"]) != UUID(second.manifest["export_id"])
    made_at = datetime.fromisoformat(first.manifest["exported_at"])
    assert abs((utc_now() - made_at).total_seconds()) < 60


async def test_a_workspace_exports_its_own_things_and_never_anothers(api_database) -> None:
    # The cross-workspace probe leaves GET /api/export out (each answer is a
    # new archive); this is where another workspace's Things are kept out.
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.thing("Дриль Аліси")
    await bob.thing("Пилка Боба")

    alices = await fetch_export(alice)
    bobs = await fetch_export(bob)

    assert [thing["name"] for thing in alices.things] == ["Дриль Аліси"]
    assert [thing["name"] for thing in bobs.things] == ["Пилка Боба"]
    assert "Пилка Боба" not in alices.document_text()


async def test_a_thing_export_is_named_after_the_thing_with_a_safe_file_name(api_database) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("../Сервер «eva-02»/x")

    named = await fetch_export(alice, f"/api/things/{thing['id']}/export")
    whole = await fetch_export(alice)

    day = named.manifest["exported_at"][:10]
    encoded = named.headers["content-disposition"].split("filename*=UTF-8''")[1]
    assert unquote(encoded) == f"Сервер eva-02 x {day}.zip"
    encoded = whole.headers["content-disposition"].split("filename*=UTF-8''")[1]
    assert unquote(encoded) == f"thinginator-export-{whole.manifest['exported_at'][:10]}.zip"

    symbols = await alice.thing("«/»")
    only_symbols = await fetch_export(alice, f"/api/things/{symbols['id']}/export")
    encoded = only_symbols.headers["content-disposition"].split("filename*=UTF-8''")[1]
    assert unquote(encoded) == f"thing {only_symbols.manifest['exported_at'][:10]}.zip"

    long = await alice.thing("я" * 200)
    long_name = await fetch_export(alice, f"/api/things/{long['id']}/export")
    encoded = long_name.headers["content-disposition"].split("filename*=UTF-8''")[1]
    assert unquote(encoded) == f"{'я' * 80} {long_name.manifest['exported_at'][:10]}.zip"


async def test_history_exports_with_the_dates_it_happened_on(api_database) -> None:
    alice = await member(api_database, "alice")
    parts = await _server_with_parts(alice)
    machine = parts["machine"]["id"]
    await alice.ok("PATCH", f"/api/things/{machine}", {"notes": "Інші нотатки"})
    listed = (await alice.ok("GET", f"/api/things/{machine}/events"))["items"]

    export = await fetch_export(alice)

    exported = export.thing("Сервер «eva-02»")["events"]
    assert len(listed) > 1 and len(exported) == len(listed)
    assert sorted(datetime.fromisoformat(event["at"]) for event in exported) == sorted(
        datetime.fromisoformat(event["created_at"]) for event in listed
    )


async def test_a_hidden_block_exports_as_hidden(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Без деталей", details_shown=False)
    await alice.thing("Без покупки", purchase_shown=False)

    export = await fetch_export(alice)

    no_details = export.thing("Без деталей")
    assert no_details["details_shown"] is False and no_details["purchase_shown"] is True
    no_purchase = export.thing("Без покупки")
    assert no_purchase["purchase_shown"] is False and no_purchase["details_shown"] is True


async def test_a_thing_exported_without_its_parent_holds_no_slot(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await alice.ok(
        "POST", "/api/classes", {"name": "Box", "fields": [{"name": "Inside", "type": "item"}]}
    )
    slot = box["fields"][0]["id"]
    outer = await alice.thing("Зовнішня", class_ids=[box["id"]])
    # Its own class carries the slot, so the field is in the export without the parent.
    inner = await alice.thing(
        "Внутрішня", parent_id=outer["id"], slot_field_id=slot, class_ids=[box["id"]]
    )

    export = await fetch_export(alice, f"/api/things/{inner['id']}/export")

    assert export.thing("Внутрішня")["classes"] == [export.class_named("Box")["id"]]
    assert "slot" not in export.thing("Внутрішня") and "parent" not in export.thing("Внутрішня")


async def test_history_loses_row_ids_and_keeps_label_numbers() -> None:
    payload = {
        "id": "row",
        "parent_id": "row",
        "asset_id": 5,
        "from_asset_id": 4,
        "name": "Лампа",
        "moved": [{"id": "row", "name": "Сарай", "field_id": "row"}],
    }

    assert scrubbed(payload) == {
        "asset_id": 5,
        "from_asset_id": 4,
        "name": "Лампа",
        "moved": [{"name": "Сарай"}],
    }


async def test_nothing_identifying_the_database_or_its_people_leaves(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    parts = await _server_with_parts(alice)
    # History entries that name other rows by id.
    other = await alice.thing("Інша полиця")
    await alice.ok("POST", f"/api/things/{parts['stick']['id']}/move", {"parent_id": other["id"]})
    _status, photo = await alice.upload(
        f"/api/things/{parts['machine']['id']}/photos", image_bytes()
    )
    me = await alice.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        files = list((await db.execute(select(ThingFile))).scalars())
    secrets = {
        me["id"],
        me["email"] or me["id"],
        me["username"],
        alice.token,
        me["workspaces"][0]["id"],
        parts["rack"]["id"],
        parts["machine"]["id"],
        parts["stick"]["id"],
        other["id"],
        parts["server"]["id"],
        parts["ram"]["id"],
        photo["id"],
        *(str(row.id) for row in files),
    }

    export = await fetch_export(alice)

    data = export.file("manifest.json") + export.file("things.json")
    text = data.decode()
    for secret in secrets:
        assert secret not in text
    # What the moved Thing's history says survives without the ids.
    moved = next(e for e in export.thing("DDR5 32 GB")["events"] if e["type"] == "moved")
    assert moved["payload"]["to"]["name"] == "Інша полиця"
    assert all(not name.endswith(tuple(secrets)) for name in export.names())


async def test_photos_keep_their_order_and_files_their_exact_bytes(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Камера")
    first = image_bytes("red")
    second = image_bytes("blue")
    await alice.upload(f"/api/things/{camera['id']}/photos", first, "перше.png")
    _status, two = await alice.upload(f"/api/things/{camera['id']}/photos", second, "друге.png")
    await alice.ok("POST", f"/api/things/{camera['id']}/photos/{two['id']}/cover")
    await alice.upload(
        f"/api/things/{camera['id']}/documents", PDF, "Гарантія.pdf", kind="warranty"
    )
    await alice.upload(f"/api/things/{camera['id']}/documents", PDF, "scan.exe", kind="warranty")

    export = await fetch_export(alice)

    thing = export.thing("Камера")
    # The cover first, as the page shows them.
    assert [photo["name"] for photo in thing["photos"]] == ["друге.png", "перше.png"]
    assert export.file(thing["photos"][0]["file"]) == second
    assert export.file(thing["photos"][1]["file"]) == first
    document = thing["documents"][0]
    assert document["name"] == "Гарантія.pdf" and document["kind"] == "warranty"
    assert export.file(document["file"]) == PDF
    # Named by what the bytes proved to be.
    assert thing["photos"][0]["file"].endswith(".png") and document["file"].endswith(".pdf")
    # Whatever name it came under.
    disguised = next(item for item in thing["documents"] if item["name"] == "scan.exe")
    assert disguised["file"].endswith(".pdf") and export.file(disguised["file"]) == PDF
    # Originals only: an import makes its own thumbnails.
    assert len([name for name in export.names() if name.startswith("files/")]) == 4


async def test_a_thing_exports_with_what_it_holds_or_alone(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    parts = await _server_with_parts(alice)
    machine = parts["machine"]["id"]
    await alice.upload(f"/api/things/{parts['stick']['id']}/photos", image_bytes())
    await alice.thing("Сусід", parent_id=parts["rack"]["id"])

    export = await fetch_export(alice, f"/api/things/{machine}/export")
    assert [thing["name"] for thing in export.things] == ["Сервер «eva-02»", "DDR5 32 GB"]
    root = export.thing("Сервер «eva-02»")
    assert "parent" not in root
    assert "filename*=UTF-8''" in export.headers["content-disposition"]
    assert export.thing("DDR5 32 GB")["slot"]
    assert len([name for name in export.names() if name.startswith("files/")]) == 1

    alone = await fetch_export(alice, f"/api/things/{machine}/export?contents=false")
    assert [thing["name"] for thing in alone.things] == ["Сервер «eva-02»"]
    assert [row["name"] for row in alone.document["classes"]] == ["Server", "Модуль пам'яті"]
    assert not [name for name in alone.names() if name.startswith("files/")]

    # A Thing in a slot exports without that slot: its parent is not there.
    child = await fetch_export(alice, f"/api/things/{parts['stick']['id']}/export")
    only = child.thing("DDR5 32 GB")
    assert "parent" not in only and "slot" not in only


async def _export_picked(alice: Member, payload: dict) -> tuple[int, dict[str, str], bytes]:
    status, headers, raw = await app_request_raw(
        "POST",
        "/api/things:export",
        body=json.dumps(payload).encode(),
        content_type="application/json",
        headers={"authorization": f"Bearer {alice.token}"},
        client_host=alice.host,
    )
    return status, {name.lower(): value for name, value in headers}, raw


def _read(raw: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert archive.testzip() is None
        return {
            "things": json.loads(archive.read("things.json"))["things"],
            "names": archive.namelist(),
        }


async def test_things_picked_export_together_as_one_thing_exports(api_database) -> None:
    alice = await member(api_database, "alice")
    parts = await _server_with_parts(alice)
    lamp = await alice.thing("Lamp")
    await alice.thing("Outside")
    picked = [parts["machine"]["id"], lamp["id"]]

    status, headers, raw = await _export_picked(alice, {"ids": picked})
    assert status == 200, raw[:300]
    names = sorted(thing["name"] for thing in _read(raw)["things"])
    # With what each holds (the RAM in the server's slot); nothing else, no lists.
    assert names == ["DDR5 32 GB", "Lamp", "Сервер «eva-02»"]
    assert "lists.json" not in _read(raw)["names"]
    assert "2 things" in unquote(headers["content-disposition"])

    status, _headers, raw = await _export_picked(alice, {"ids": picked, "contents": False})
    assert status == 200
    assert sorted(thing["name"] for thing in _read(raw)["things"]) == ["Lamp", "Сервер «eva-02»"]

    # One the workspace does not have fails it whole.
    bob = await member(api_database, "bob")
    theirs = await bob.thing("Bob's")
    status, body, _ = await alice.call(
        "POST", "/api/things:export", {"ids": [lamp["id"], theirs["id"]]}
    )
    assert status == 404 and body["detail"]["code"] == "thing.not_found"


async def test_classes_no_thing_of_a_part_uses_stay_out_of_it(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("POST", "/api/classes", {"name": "Unused"})
    plain = await alice.thing("Plain")

    export = await fetch_export(alice, f"/api/things/{plain['id']}/export")

    assert export.document["classes"] == []


async def test_builtin_block_visibility_and_custom_fields_export(api_database) -> None:
    alice = await member(api_database, "alice")
    builtin = await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": ["serial_number"],
            "fields": [{"name": "Прошивка", "type": "text"}, {"name": "Вага", "type": "number"}],
        },
    )
    await alice.edit_class_ok(
        "/api/classes/builtin/purchase",
        {"hidden_fields": ["vendor"], "fields": [{"name": "Чек", "type": "text"}]},
    )
    firmware = builtin["custom_fields"][0]["id"]
    camera = await alice.thing("Камера", field_values=[{"field_id": firmware, "value": "2.10"}])
    await alice.ok("DELETE", f"/api/things/{camera['id']}/builtin/purchase")

    export = await fetch_export(alice)

    details = export.document["builtin"]["details"]
    assert details["hidden_fields"] == ["serial_number"]
    assert [item["name"] for item in details["fields"]] == ["Прошивка", "Вага"]
    purchase = export.document["builtin"]["purchase"]
    assert purchase["hidden_fields"] == ["vendor"]
    assert [item["name"] for item in purchase["fields"]] == ["Чек"]
    thing = export.thing("Камера")
    assert thing["purchase_shown"] is False and thing["details_shown"] is True
    assert thing["values"] == [{"field": details["fields"][0]["id"], "text": "2.10"}]


async def _join(api_database, alice: Member, bob: Member, role: str) -> dict[str, str]:
    alice_me = await alice.ok("GET", "/api/auth/me")
    workspace = alice_me["workspaces"][0]["id"]
    bob_me = await bob.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(workspace_id=UUID(workspace), user_id=UUID(bob_me["id"]), role=role)
        )
        await db.commit()
    return {"authorization": f"Bearer {bob.token}", "x-workspace-id": workspace}


async def test_owners_and_editors_export_viewers_do_not(api_database) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Mine")
    editor = await member(api_database, "bob")
    viewer = await member(api_database, "carol")
    editor_headers = await _join(api_database, alice, editor, "editor")
    viewer_headers = await _join(api_database, alice, viewer, "viewer")

    for path in ("/api/export", f"/api/things/{thing['id']}/export"):
        status, _headers, raw = await app_request_raw(
            "GET", path, headers=editor_headers, client_host=editor.host
        )
        assert status == 200
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            assert b"Mine" in archive.read("things.json")
        status, _headers, _raw = await app_request_raw(
            "GET", path, headers=viewer_headers, client_host=viewer.host
        )
        assert status == 403


async def test_another_workspaces_thing_answers_not_found(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    mine = await alice.thing("Secret")

    status, _body, _ = await bob.call("GET", f"/api/things/{mine['id']}/export")
    assert status == 404

    theirs = await fetch_export(bob)
    assert theirs.things == []


async def test_an_empty_workspace_exports_an_empty_archive(api_database) -> None:
    alice = await member(api_database, "alice")

    empty = await fetch_export(alice)

    assert empty.things == [] and empty.document["classes"] == []
    assert empty.document["builtin"] == {}


async def test_what_is_empty_is_left_out_not_made_up(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bare = await alice.ok(
        "POST", "/api/classes", {"name": "Голий", "fields": [{"name": "Поле", "type": "text"}]}
    )
    thing = await alice.thing("Голе", class_ids=[bare["id"]])
    await alice.upload(f"/api/things/{thing['id']}/photos", image_bytes(), "фото.png")

    export = await fetch_export(alice)

    assert export.class_named("Голий") == {
        "id": "c1",
        "name": "Голий",
        "fields": [{"id": "f1", "name": "Поле", "type": "text"}],
    }
    out = export.thing("Голе")
    assert set(out) == {
        "id",
        "name",
        "status",
        "quantity",
        "asset_id",
        "updated_at",
        "created_at",
        "classes",
        "photos",
        "events",
        "details_shown",
        "purchase_shown",
    }
    assert set(out["photos"][0]) == {"file", "name", "added_at"}


async def test_exports_are_limited_per_client(api_database) -> None:
    alice = await member(api_database, "alice")

    for _ in range(6):
        assert (await alice.download("/api/export"))[0] == 200

    status, headers, _raw = await alice.download("/api/export")
    assert status == 429
    assert int(headers["retry-after"]) > 0


@pytest.mark.parametrize(
    "change",
    [
        {"max_things": 1},
        {"max_json_bytes": 200},
        {"max_json_containers": 3},
        {"max_entries": 2},
        {"max_bytes": 1000},
        {"max_uncompressed_bytes": 1000},
    ],
)
async def test_an_export_is_not_held_to_what_one_import_reads(
    api_database, storage, limits, change
) -> None:
    """A backup of a workspace larger than one import takes is still written,
    and so is one Thing whose files are more than one upload may be."""

    alice = await member(api_database, "alice")
    for name in ("One", "Two"):
        thing = await alice.thing(name, notes="n" * 300)
    await alice.upload(f"/api/things/{thing['id']}/photos", image_bytes())
    await alice.ok("POST", "/api/lists", {"kind": "dynamic", "name": "Notes", "q": "n"})
    limits(**change)

    whole = await fetch_export(alice)
    alone = await fetch_export(alice, f"/api/things/{thing['id']}/export")

    assert sorted(whole.names()) == ["files/1.png", "lists.json", "manifest.json", "things.json"]
    assert [item["name"] for item in whole.things] == ["One", "Two"]
    assert [item["name"] for item in alone.things] == ["Two"]
    assert "files/1.png" in alone.names()


@pytest.mark.parametrize(
    ("change", "limit"),
    [
        ({"max_things": 1}, "THING_IMPORT_MAX_THINGS"),
        ({"max_json_containers": 3}, "THING_IMPORT_MAX_JSON_CONTAINERS"),
        ({"max_json_bytes": 200}, "THING_IMPORT_MAX_JSON_BYTES"),
        ({"max_entries": 2}, "THING_IMPORT_MAX_ENTRIES"),
        ({"max_uncompressed_bytes": 1000}, "THING_IMPORT_MAX_UNCOMPRESSED_BYTES"),
        ({"max_bytes": 1000}, "THING_IMPORT_MAX_BYTES"),
    ],
)
async def test_an_export_one_import_cannot_take_is_refused_naming_the_limit(
    api_database, storage, limits, change, limit
) -> None:
    alice = await member(api_database, "alice")
    for name in ("One", "Two"):
        thing = await alice.thing(name, notes="n" * 300)
    await alice.upload(f"/api/things/{thing['id']}/photos", image_bytes())
    export = await fetch_export(alice)
    limits(**change)

    bob = await member(api_database, "bob")
    status, body = await upload_own(bob, export.raw)

    assert status == 413, body
    detail = body["detail"]
    assert detail["params"]["limit"] == limit
    assert "import it in parts" in detail["message"] and limit in detail["message"]


async def _export_within(alice: Member, max_json_bytes: int):
    from app.main import app
    from app.transport.dependencies import get_export_max_json_bytes

    app.dependency_overrides[get_export_max_json_bytes] = lambda: max_json_bytes
    try:
        return await alice.call("GET", "/api/export")
    finally:
        app.dependency_overrides.pop(get_export_max_json_bytes, None)


async def test_an_export_larger_than_the_server_prepares_says_what_to_do(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("One", notes="n" * 300)

    status, body, _ = await _export_within(alice, 200)

    assert status == 413
    detail = body["detail"]
    assert detail["code"] == "export.too_large"
    assert detail["params"] == {"max_json_bytes": 200, "limit": "THING_EXPORT_MAX_JSON_BYTES"}
    assert "export a part of it" in detail["message"]


async def test_the_lists_count_towards_what_an_export_prepares(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("One")
    for number in range(4):
        await alice.ok(
            "POST",
            "/api/lists",
            {"kind": "static", "name": f"L{number}", "description": "d" * 2000},
        )
    export = await fetch_export(alice)
    things, lists = len(export.file("things.json")), len(export.file("lists.json"))

    # Room for the Things and the manifest, not for the lists as well.
    status, body, _ = await _export_within(alice, things + 1000)

    assert lists > 4000
    assert (status, body["detail"]["code"]) == (413, "export.too_large")


async def test_a_file_gone_from_the_store_leaves_a_complete_archive(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Камера")
    kept = image_bytes("red")
    await alice.upload(f"/api/things/{camera['id']}/photos", kept, "kept.png")
    _status, gone = await alice.upload(
        f"/api/things/{camera['id']}/photos", image_bytes("blue"), "gone.png"
    )
    me = await alice.ok("GET", "/api/auth/me")
    storage.remove(UUID(me["workspaces"][0]["id"]), UUID(gone["id"]))

    export = await fetch_export(alice)

    listed = export.thing("Камера")["photos"]
    assert [photo["name"] for photo in listed] == ["kept.png", "gone.png"]
    assert export.file(listed[0]["file"]) == kept
    assert listed[1]["file"] not in export.names()


async def test_an_archive_names_the_files_it_could_not_hold(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera")
    await alice.upload(f"/api/things/{camera['id']}/photos", image_bytes("red"), "kept.png")
    _status, gone = await alice.upload(
        f"/api/things/{camera['id']}/photos", image_bytes("blue"), "gone.png"
    )
    me = await alice.ok("GET", "/api/auth/me")
    storage.remove(UUID(me["workspaces"][0]["id"]), UUID(gone["id"]))

    export = await fetch_export(alice)

    gone_entry = export.thing("Camera")["photos"][1]["file"]
    assert json.loads(export.file("missing.json")) == {"files": [gone_entry]}
    # The archive still imports: the photo that is not in it is skipped with a warning.
    bob = await member(api_database, "bob")
    done = await import_own(api_database, bob, export.raw)
    assert done["status"] == "done"
    assert done["result"]["photos"] == 1
    # Said once: the list of missing files is part of the export's own layout.
    assert warning_counts(done["preview"]["warnings"]) == {"attachment_missing": 1}


async def test_a_text_document_keeps_its_extension_in_the_archive(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera")
    documents = f"/api/things/{camera['id']}/documents"
    await alice.upload(documents, "Нотатка".encode(), "note.txt")
    await alice.upload(documents, PDF, "manual.pdf")

    export = await fetch_export(alice)

    entries = {row["name"]: row["file"] for row in export.thing("Camera")["documents"]}
    assert {name: entry.rpartition(".")[2] for name, entry in entries.items()} == {
        "note.txt": "txt",
        "manual.pdf": "pdf",
    }
    assert export.file(entries["note.txt"]) == "Нотатка".encode()


async def test_an_archive_holding_every_file_has_no_list_of_missing_ones(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera")
    await alice.upload(f"/api/things/{camera['id']}/photos", image_bytes("red"), "kept.png")

    export = await fetch_export(alice)

    assert "missing.json" not in export.names()


async def test_an_export_reads_one_moment_and_holds_no_transaction_while_it_is_sent(
    api_database, monkeypatch
) -> None:
    from app.transport.http import exports as export_routes

    alice = await member(api_database, "alice")
    await alice.thing("Lamp")
    seen: dict = {}
    read_snapshot = commands.read_snapshot
    archive_chunks = export_routes.archive_chunks

    async def spying_read(db, *args, **kwargs):
        seen["db"] = db
        if db.get_bind().dialect.name == "postgresql":
            seen["isolation"] = await db.scalar(text("SHOW transaction_isolation"))
        return await read_snapshot(db, *args, **kwargs)

    def spying_chunks(snapshot, store):
        seen["open_when_sent"] = seen["db"].in_transaction()
        return archive_chunks(snapshot, store)

    monkeypatch.setattr(commands, "read_snapshot", spying_read)
    monkeypatch.setattr(export_routes, "archive_chunks", spying_chunks)

    await fetch_export(alice)

    assert seen["open_when_sent"] is False
    if seen["db"].get_bind().dialect.name == "postgresql":
        assert seen["isolation"] == "repeatable read"


async def test_one_export_is_read_at_a_time_and_another_is_told_to_come_back(
    api_database, monkeypatch
) -> None:
    alice = await member(api_database, "alice")
    monkeypatch.setattr(commands, "PREPARE_WAIT_SECONDS", 0.05)
    slot = commands._prepare_slot()

    holder = object()
    await slot.acquire_on_behalf_of(holder)
    try:
        status, headers, raw = await alice.download("/api/export")
    finally:
        slot.release_on_behalf_of(holder)

    assert status == 503
    assert json.loads(raw)["detail"]["code"] == "export.busy"
    assert headers["retry-after"] == "60"
    assert (await alice.download("/api/export"))[0] == 200


async def test_no_connection_waits_for_the_slot(api_database, monkeypatch) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Lamp")
    seen: list[bool] = []
    me = await alice.ok("GET", "/api/auth/me")
    workspace = SimpleNamespace(workspace_id=UUID(me["workspaces"][0]["id"]))
    real_slot = commands._prepare_slot()

    async with api_database.session_factory() as db:

        class SpyingSlot:
            async def acquire(self) -> None:
                seen.append(db.in_transaction())
                await real_slot.acquire()

            def release(self) -> None:
                real_slot.release()

        monkeypatch.setattr(commands, "_prepare_slot", SpyingSlot)
        # As the request's session has it: the authorization's reads still open.
        await db.execute(select(1))
        assert db.in_transaction()

        await commands.prepare_export(
            None,
            True,
            workspace,
            db,
            MiB,
            "test",
        )

    assert seen == [False]


@pytest.mark.parametrize("spec_version", ["2.3", "2.4"])
async def test_a_response_whose_client_went_away_closes_the_file_it_was_reading(
    tmp_path: Path, spec_version: str
) -> None:
    from starlette.requests import ClientDisconnect

    from app.transport.http.exports import _ZipResponse

    guard = DiskSpaceGuard(tmp_path, 1, statvfs=lambda _path: _Stats())
    store = DiskFileStore(tmp_path / "files", guard)
    workspace_id = UUID("00000000-0000-7000-8000-000000000001")
    file_id = UUID("00000000-0000-7000-8000-000000000002")
    store.write(workspace_id, file_id, {Variant.ORIGINAL: b"x" * (2 * MiB)})
    opened = []
    original_open = store.open

    def spying_open(*args):
        opened.append(original_open(*args))
        return opened[-1]

    store.open = spying_open
    snapshot = ExportSnapshot(
        workspace_id=workspace_id,
        exported_at=utc_now(),
        manifest=b"{}",
        things=b"{}",
        files=[ExportedFile(file_id, "files/1.pdf", 2 * MiB)],
        file_name="x.zip",
    )
    response = _ZipResponse(export_archive.archive_chunks(snapshot, store), "x.zip")
    sent = {"bodies": 0}
    gone = anyio.Event()

    # Before ASGI 2.4, which is what uvicorn declares, a client that goes away is
    # a message; from 2.4 on, it is the send that fails.
    async def receive():
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.body":
            sent["bodies"] += 1
            if sent["bodies"] == 2:
                if spec_version == "2.4":
                    raise OSError("the client went away")
                gone.set()
                await anyio.sleep_forever()

    scope = {"type": "http", "asgi": {"spec_version": spec_version}, "method": "GET", "path": "/"}
    with anyio.fail_after(5), contextlib.suppress(ClientDisconnect):
        await response(scope, receive, send)

    assert opened and opened[0].handle.closed


async def test_a_file_that_fails_while_read_ends_in_a_broken_download(tmp_path: Path) -> None:
    guard = DiskSpaceGuard(tmp_path, 1, statvfs=lambda _path: _Stats())
    store = DiskFileStore(tmp_path / "files", guard)
    workspace_id = UUID("00000000-0000-7000-8000-000000000001")
    file_id = UUID("00000000-0000-7000-8000-000000000002")
    store.write(workspace_id, file_id, {Variant.ORIGINAL: b"x" * (2 * MiB)})
    original_open = store.open

    def failing_open(*args):
        stored = original_open(*args)
        real_read = stored.handle.read
        reads = iter([real_read, None])

        class Handle:
            closed = False

            def read(self, size: int) -> bytes:
                step = next(reads)
                if step is None:
                    raise OSError("the disk went away")
                return step(size)

            def close(self) -> None:
                stored_handle.close()

        stored_handle = stored.handle
        stored.handle = Handle()
        return stored

    store.open = failing_open
    snapshot = ExportSnapshot(
        workspace_id=workspace_id,
        exported_at=utc_now(),
        manifest=b"{}",
        things=b"{}",
        files=[ExportedFile(file_id, "files/1.pdf", 2 * MiB)],
        file_name="x.zip",
    )
    received = bytearray()

    with pytest.raises(OSError, match="the disk went away"):
        async for chunk in export_archive.archive_chunks(snapshot, store):
            received += chunk

    # No central directory: nothing can take the partial bytes for a whole ZIP.
    assert b"PK\x01\x02" not in received and b"PK\x05\x06" not in received
    assert received


async def test_files_leave_in_chunks_never_whole(tmp_path: Path) -> None:
    guard = DiskSpaceGuard(tmp_path, 1, statvfs=lambda _path: _Stats())
    store = DiskFileStore(tmp_path / "files", guard)
    workspace_id = UUID("00000000-0000-7000-8000-000000000001")
    file_id = UUID("00000000-0000-7000-8000-000000000002")
    data = bytes(range(256)) * 4096 * 8  # 8 MiB
    store.write(workspace_id, file_id, {Variant.ORIGINAL: data})
    snapshot = ExportSnapshot(
        workspace_id=workspace_id,
        exported_at=utc_now(),
        manifest=b"{}",
        things=b"{}",
        files=[ExportedFile(file_id, "files/1.pdf", len(data))],
        file_name="x.zip",
    )

    chunks = [chunk async for chunk in export_archive.archive_chunks(snapshot, store)]

    assert max(len(chunk) for chunk in chunks) <= export_archive.CHUNK_BYTES + 1024
    with zipfile.ZipFile(io.BytesIO(b"".join(chunks))) as archive:
        assert archive.read("files/1.pdf") == data


async def test_a_client_that_goes_away_closes_the_file_being_read(tmp_path: Path) -> None:
    guard = DiskSpaceGuard(tmp_path, 1, statvfs=lambda _path: _Stats())
    store = DiskFileStore(tmp_path / "files", guard)
    workspace_id = UUID("00000000-0000-7000-8000-000000000001")
    file_id = UUID("00000000-0000-7000-8000-000000000002")
    store.write(workspace_id, file_id, {Variant.ORIGINAL: b"x" * (2 * MiB)})
    opened = []
    original_open = store.open

    def spying_open(*args):
        stored = original_open(*args)
        opened.append(stored)
        return stored

    store.open = spying_open
    snapshot = ExportSnapshot(
        workspace_id=workspace_id,
        exported_at=utc_now(),
        manifest=b"{}",
        things=b"{}",
        files=[ExportedFile(file_id, "files/1.pdf", 2 * MiB)],
        file_name="x.zip",
    )

    stream = export_archive.archive_chunks(snapshot, store)
    with anyio.fail_after(5):
        await anext(stream)  # the JSON files
        await anext(stream)  # the first chunk of the file
        assert not opened[0].handle.closed
        await stream.aclose()

    assert opened[0].handle.closed
