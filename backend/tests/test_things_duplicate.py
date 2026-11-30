"""Duplicating a Thing: what the copy takes, what it leaves, and where it goes."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from inator_backend_kit import DiskSpaceGuard
from sqlalchemy import make_url

from app.infrastructure.file_store import DiskFileStore, get_file_store
from tests.databases import database_bundle
from tests.files_support import PDF, image_bytes
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


@pytest.fixture
def file_store(tmp_path: Path) -> Iterator[DiskFileStore]:
    from app.main import app

    store = DiskFileStore(tmp_path / "thing-files", DiskSpaceGuard(tmp_path, 0))
    app.dependency_overrides[get_file_store] = lambda: store
    try:
        yield store
    finally:
        app.dependency_overrides.pop(get_file_store, None)


async def _duplicate(alice: Member, thing: dict) -> dict:
    status, body, _ = await alice.call("POST", f"/api/things/{thing['id']}/duplicate")
    assert status == 201, body
    return body


async def _events(alice: Member, thing: dict) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing['id']}/events"))["items"]


async def _builtin_field(alice: Member, block: str, name: str) -> str:
    out = await alice.edit_class_ok(
        f"/api/classes/builtin/{block}",
        {"hidden_fields": [], "fields": [{"name": name, "type": "text"}]},
    )
    return out["custom_fields"][0]["id"]


async def _server(alice: Member) -> dict:
    """A server in a rack, with everything a Thing can have recorded about it."""

    memory = await alice.ok("POST", "/api/classes", {"name": "Модуль пам'яті"})
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {
                    "name": "RAM",
                    "type": "item",
                    "min": 1,
                    "max": 8,
                    "accepts_class_ids": [memory["id"]],
                },
                {"name": "Hostname", "type": "text", "required": True},
                {"name": "Cores", "type": "number"},
            ],
        },
    )
    psu = await alice.ok(
        "POST", "/api/classes", {"name": "PSU", "fields": [{"name": "Watts", "type": "number"}]}
    )
    firmware = await _builtin_field(alice, "details", "Firmware")
    rack = await alice.thing("Стійка в гаражі", is_place=True)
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
        status="wanted",
        class_ids=[server["id"], psu["id"]],
    )
    by_name = {item["name"]: item["id"] for item in server["fields"]}
    machine = await alice.ok(
        "PATCH",
        f"/api/things/{machine['id']}",
        {
            "field_values": [
                {"field_id": by_name["Hostname"], "value": "eva-02"},
                {"field_id": by_name["Cores"], "value": "16"},
                {"field_id": psu["fields"][0]["id"], "value": "850"},
                {"field_id": firmware, "value": "2.10"},
            ]
        },
    )
    await alice.ok(
        "PUT", f"/api/things/{machine['id']}/slots/{by_name['RAM']}", {"min": 2, "max": 4}
    )
    stick = await alice.thing(
        "DDR5 32 GB",
        parent_id=machine["id"],
        slot_field_id=by_name["RAM"],
        class_ids=[memory["id"]],
    )
    return {"rack": rack, "machine": machine, "stick": stick, "ram": by_name["RAM"]}


def _recorded(thing: dict) -> dict:
    """What a copy must carry over as it is."""

    keys = (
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
        "notes",
        "tags",
        "parent_id",
        "path",
        "classes",
        "details_shown",
        "purchase_shown",
        "builtin_fields",
    )
    return {key: thing[key] for key in keys}


def _classes(thing: dict) -> list:
    """Its classes with their values and slot limits, without what fills the slots."""

    return [
        {
            "id": block["id"],
            "fields": [
                {key: value for key, value in field.items() if key not in {"slot"}}
                | (
                    {"limits": {k: field["slot"][k] for k in ("min", "max")}}
                    if field.get("slot")
                    else {}
                )
                for field in block["fields"]
            ],
        }
        for block in thing["applied_classes"]
    ]


async def test_a_copy_takes_everything_recorded_about_the_thing(api_database) -> None:
    alice = await member(api_database, "alice")
    made = await _server(alice)
    machine = await alice.ok("GET", f"/api/things/{made['machine']['id']}")

    copy = await _duplicate(alice, machine)

    assert copy["id"] != machine["id"]
    assert copy["name"] == "Сервер «eva-02» (copy)"
    assert _recorded(copy) == _recorded(machine)
    assert _classes(copy) == _classes(machine)
    # As it reads back, not only as the answer said.
    again = await alice.ok("GET", f"/api/things/{copy['id']}")
    assert _recorded(again) == _recorded(machine) and _classes(again) == _classes(machine)
    # The original is as it was.
    assert await alice.ok("GET", f"/api/things/{machine['id']}") == machine


async def test_a_copy_leaves_what_is_inside_maintenance_and_history(
    api_database, file_store
) -> None:
    alice = await member(api_database, "alice")
    made = await _server(alice)
    machine = made["machine"]
    await alice.ok("POST", f"/api/things/{machine['id']}/maintenance", {"title": "Dust it"})

    copy = await _duplicate(alice, machine)

    assert copy["children_count"] == copy["descendants_count"] == 0
    assert (await alice.ok("GET", f"/api/things/{copy['id']}/maintenance"))["items"] == []
    ram = next(
        field
        for block in copy["applied_classes"]
        for field in block["fields"]
        if field["id"] == made["ram"]
    )
    assert ram["slot"]["children"] == [] and ram["slot"]["overridden"]
    # The original keeps its own.
    original = await alice.ok("GET", f"/api/things/{machine['id']}")
    assert original["children_count"] == 1
    kept = await alice.ok("GET", f"/api/things/{machine['id']}/maintenance")
    assert [entry["title"] for entry in kept["items"]] == ["Dust it"]
    inside = await alice.ok("GET", "/api/things", parent_id=copy["id"])
    assert inside["total"] == 0


async def _photos(alice: Member, thing: dict) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing['id']}/photos"))["items"]


async def _photo_bytes(alice: Member, thing: dict, photo: dict, variant: str) -> bytes | None:
    status, _headers, body = await alice.download(
        f"/api/things/{thing['id']}/photos/{photo['id']}/{variant}"
    )
    return body if status == 200 else None


async def test_a_copy_has_the_photos_in_their_order_with_the_same_cover(
    api_database, file_store
) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.ok("POST", "/api/things", {"name": "Lamp"})
    red, green, blue = (image_bytes(color) for color in ("red", "green", "blue"))
    for data in (red, green, blue):
        status, _ = await alice.upload(f"/api/things/{lamp['id']}/photos", data, "p.png")
        assert status == 201
    # The cover is not the first one uploaded.
    third = (await _photos(alice, lamp))[2]
    await alice.ok("POST", f"/api/things/{lamp['id']}/photos/{third['id']}/cover")
    lamp = await alice.ok("GET", f"/api/things/{lamp['id']}")
    photos = await _photos(alice, lamp)

    copy = await _duplicate(alice, lamp)

    assert copy["photos_count"] == 3 and copy["cover"] is not None
    # The cover the new page shows is the copy's own, and it reads.
    assert copy["cover"] != lamp["cover"]
    copies = await _photos(alice, copy)
    assert [(p["name"], p["size_bytes"], p["is_cover"]) for p in copies] == [
        (p["name"], p["size_bytes"], p["is_cover"]) for p in photos
    ]
    assert not {p["id"] for p in copies} & {p["id"] for p in photos}
    assert [await _photo_bytes(alice, copy, p, "original") for p in copies] == [blue, red, green]
    assert await alice.ok("GET", f"/api/things/{copy['id']}") == copy


async def test_removing_either_things_photo_leaves_the_others_file(
    api_database, file_store
) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.ok("POST", "/api/things", {"name": "Lamp"})
    red = image_bytes("red")
    status, _ = await alice.upload(f"/api/things/{lamp['id']}/photos", red, "p.png")
    assert status == 201
    copy = await _duplicate(alice, lamp)
    [original_photo] = await _photos(alice, lamp)
    [copied_photo] = await _photos(alice, copy)

    # The copy's photo deleted: the original still has its file and thumbnail.
    await alice.ok("DELETE", f"/api/things/{copy['id']}/photos/{copied_photo['id']}")
    assert await _photo_bytes(alice, lamp, original_photo, "original") == red
    assert await _photo_bytes(alice, lamp, original_photo, "thumbnail") is not None

    # And the other way round: a second copy outlives the original Thing.
    second = await _duplicate(alice, lamp)
    [second_photo] = await _photos(alice, second)
    await alice.ok("DELETE", f"/api/things/{lamp['id']}")
    assert await _photo_bytes(alice, second, second_photo, "original") == red
    assert await _photo_bytes(alice, second, second_photo, "thumbnail") is not None


async def _documents(alice: Member, thing: dict) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing['id']}/documents"))["items"]


async def _document_bytes(alice: Member, thing: dict, document: dict) -> bytes | None:
    status, _headers, body = await alice.download(
        f"/api/things/{thing['id']}/documents/{document['id']}/file"
    )
    return body if status == 200 else None


def _described(documents: list[dict]) -> list[tuple]:
    return [(d["name"], d["kind"], d["content_type"], d["size_bytes"]) for d in documents]


# Three documents told apart by their bytes, uploaded in this order.
_PAPERS = [
    (PDF + b"%manual\n", "manual.pdf", "manual"),
    (PDF + b"%receipt from the shop\n", "receipt.pdf", "receipt"),
    (PDF + b"%no kind given\n", "notes.pdf", None),
]


async def _thing_with_documents(alice: Member) -> dict:
    lamp = await alice.ok("POST", "/api/things", {"name": "Lamp"})
    for data, name, kind in _PAPERS:
        fields = {"kind": kind} if kind else {}
        status, body = await alice.upload(
            f"/api/things/{lamp['id']}/documents", data, name, **fields
        )
        assert status == 201, body
    return lamp


async def test_a_copy_has_the_documents_in_their_order_each_a_file_of_its_own(
    api_database, file_store
) -> None:
    alice = await member(api_database, "alice")
    lamp = await _thing_with_documents(alice)
    documents = await _documents(alice, lamp)
    assert _described(documents) == [
        (name, kind, "application/pdf", len(data)) for data, name, kind in _PAPERS
    ]

    copy = await _duplicate(alice, lamp)

    assert copy["documents_count"] == len(_PAPERS)
    copies = await _documents(alice, copy)
    # The same names, kinds and order, under ids of their own.
    assert _described(copies) == _described(documents)
    assert not {d["id"] for d in copies} & {d["id"] for d in documents}
    assert all(d["thing_id"] == copy["id"] for d in copies)
    assert [await _document_bytes(alice, copy, d) for d in copies] == [p[0] for p in _PAPERS]
    # Every stored file, the copies' too, is a file of its own: no hard links.
    stored = [path for path in file_store.root.rglob("*") if path.is_file()]
    assert len(stored) == 2 * len(_PAPERS)
    assert [path for path in stored if path.stat().st_nlink != 1] == []
    # The original is as it was.
    assert await _documents(alice, lamp) == documents


async def test_changing_either_things_document_leaves_the_others(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    lamp = await _thing_with_documents(alice)
    copy = await _duplicate(alice, lamp)
    manual, receipt, notes = await _documents(alice, lamp)
    copied_manual, copied_receipt, _copied_notes = await _documents(alice, copy)

    # The copy's manual deleted and its receipt renamed: the original keeps both as they were.
    await alice.ok("DELETE", f"/api/things/{copy['id']}/documents/{copied_manual['id']}")
    await alice.ok(
        "PATCH",
        f"/api/things/{copy['id']}/documents/{copied_receipt['id']}",
        {"name": "Copy's receipt", "kind": "warranty"},
    )
    assert await _documents(alice, lamp) == [manual, receipt, notes]
    assert [await _document_bytes(alice, lamp, d) for d in (manual, receipt, notes)] == [
        p[0] for p in _PAPERS
    ]
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["documents_count"] == 3
    assert (await alice.ok("GET", f"/api/things/{copy['id']}"))["documents_count"] == 2

    # And the other way round: the original deleted, a copy's documents still read.
    second = await _duplicate(alice, lamp)
    await alice.ok("DELETE", f"/api/things/{lamp['id']}/documents/{notes['id']}")
    await alice.ok("DELETE", f"/api/things/{lamp['id']}")
    kept = await _documents(alice, second)
    assert _described(kept) == _described([manual, receipt, notes])
    assert [await _document_bytes(alice, second, d) for d in kept] == [p[0] for p in _PAPERS]


async def test_a_duplicate_whose_commit_fails_removes_the_copies_it_stored(
    api_database, file_store, monkeypatch
) -> None:
    from app.transport.http import things as things_routes

    alice = await member(api_database, "alice")
    lamp = await alice.ok("POST", "/api/things", {"name": "Lamp"})
    await alice.upload(f"/api/things/{lamp['id']}/photos", image_bytes(), "p.png")
    stored = sorted(path for path in file_store.root.rglob("*") if path.is_file())
    real_factory = things_routes.mutation_uow_factory

    class FailingCommit(Exception):
        pass

    def failing_factory(db):
        factory = real_factory(db)

        def make():
            uow = factory()

            async def commit():
                raise FailingCommit

            uow.commit = commit
            return uow

        return make

    monkeypatch.setattr(things_routes, "mutation_uow_factory", failing_factory)
    with pytest.raises(FailingCommit):
        await alice.call("POST", f"/api/things/{lamp['id']}/duplicate")
    monkeypatch.undo()

    assert sorted(path for path in file_store.root.rglob("*") if path.is_file()) == stored
    assert (await alice.ok("GET", "/api/things"))["total"] == 1


async def test_the_copy_history_is_one_entry_and_the_original_gets_none(api_database) -> None:
    alice = await member(api_database, "alice")
    made = await _server(alice)
    machine = made["machine"]
    before = await _events(alice, machine)

    copy = await _duplicate(alice, machine)

    (only,) = await _events(alice, copy)
    assert only["event_type"] == "duplicated"
    assert only["payload"]["from"] == {
        "id": machine["id"],
        "name": machine["name"],
        "is_place": False,
    }
    assert only["payload"]["name"] == copy["name"]
    assert only["payload"]["asset_id"] == copy["asset_id"]
    assert only["payload"]["from_asset_id"] == machine["asset_id"]
    assert only["payload"]["parent"]["id"] == made["rack"]["id"]
    assert only["payload"]["status"] == "wanted"
    assert sorted(only["payload"]["tags"]) == ["Rack", "Залізо"]
    assert await _events(alice, machine) == before


async def test_a_slotted_thing_is_copied_beside_it_without_a_slot(api_database) -> None:
    alice = await member(api_database, "alice")
    made = await _server(alice)

    copy = await _duplicate(alice, made["stick"])

    assert copy["parent_id"] == made["machine"]["id"]
    assert copy["slot"] is None and copy["slot_field_id"] is None
    assert copy["classes"] == made["stick"]["classes"]
    machine = await alice.ok("GET", f"/api/things/{made['machine']['id']}")
    ram = next(
        field
        for block in machine["applied_classes"]
        for field in block["fields"]
        if field["id"] == made["ram"]
    )
    assert [child["id"] for child in ram["slot"]["children"]] == [made["stick"]["id"]]
    assert machine["children_count"] == 2
    unslotted = await alice.ok("GET", "/api/things", parent_id=machine["id"], slotted="false")
    assert [item["id"] for item in unslotted["items"]] == [copy["id"]]


async def test_a_copy_gets_the_next_asset_id_and_a_top_level_thing_stays_top_level(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    first = await alice.thing("Drill")
    await alice.thing("Battery", asset_id=41)

    copy = await _duplicate(alice, first)

    assert copy["asset_id"] == 42 and copy["asset_label"] == "000-042"
    assert copy["parent_id"] is None and copy["path"] == []
    second = await _duplicate(alice, copy)
    assert second["name"] == "Drill (copy) (copy)" and second["asset_id"] == 43


async def test_a_hidden_block_and_a_place_are_copied_as_they_are(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await alice.thing("Коробка", is_place=True, notes="Кабелі")
    assert box["purchase_shown"] is False
    bare = await alice.ok(
        "PATCH", f"/api/things/{(await alice.thing('Bare'))['id']}", {"details_shown": False}
    )

    box_copy = await _duplicate(alice, box)
    bare_copy = await _duplicate(alice, bare)

    assert (box_copy["is_place"], box_copy["purchase_shown"], box_copy["notes"]) == (
        True,
        False,
        "Кабелі",
    )
    assert (bare_copy["details_shown"], bare_copy["purchase_shown"]) == (False, True)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Ш" * 200, "Ш" * 193 + " (copy)"),
        ("a" * 192 + " " + "b" * 7, "a" * 192 + " (copy)"),
        # A letter and its combining mark (``й`` as ``и`` + breve) are not split.
        ("x" * 192 + "й" + "z" * 6, "x" * 192 + " (copy)"),
        ("Дриль", "Дриль (copy)"),
        ("\u0306" * 200, "(copy)"),
        # A variation selector, a Thai vowel, a Devanagari matra stay with their letter.
        ("a" * 192 + "\u2764\ufe0f" + "z" * 6, "a" * 192 + " (copy)"),
        ("a" * 192 + "\u0e01\u0e31" + "z" * 6, "a" * 192 + " (copy)"),
        ("a" * 192 + "\u0915\u093e" + "z" * 6, "a" * 192 + " (copy)"),
        # A joined emoji is cut before it, whichever side of the joiner the cut falls.
        ("a" * 191 + "\U0001f469\u200d\U0001f4bb" + "z" * 6, "a" * 191 + " (copy)"),
        ("a" * 192 + "\U0001f469\u200d\U0001f4bb" + "z" * 5, "a" * 192 + " (copy)"),
        # A skin tone stays with its hand; a flag is not split in two.
        ("a" * 192 + "\U0001f44b\U0001f3fd" + "z" * 6, "a" * 192 + " (copy)"),
        ("a" * 192 + "\U0001f1fa\U0001f1e6" + "z" * 6, "a" * 192 + " (copy)"),
        # A conjunct, a subdivision flag, a decomposed Hangul syllable stay whole.
        ("a" * 191 + "\u0915\u094d\u0937" + "z" * 6, "a" * 191 + " (copy)"),
        (
            "a" * 192 + "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f",
            "a" * 192 + " (copy)",
        ),
        ("a" * 192 + "\u1112\u1161\u11ab" + "z" * 5, "a" * 192 + " (copy)"),
        (
            "a" * 191 + "\U0001f1fa\U0001f1e6\U0001f1f5\U0001f1f1" + "z" * 5,
            "a" * 191 + "\U0001f1fa\U0001f1e6 (copy)",
        ),
    ],
)
async def test_a_long_name_gives_way_to_the_suffix(api_database, name, expected) -> None:
    alice = await member(api_database, "names")
    thing = await alice.thing(name)

    copy = await _duplicate(alice, thing)

    assert copy["name"] == expected and len(copy["name"]) <= 200
    # Found by its name like any other.
    found = await alice.ok("GET", "/api/things", q=expected[:20], sort="added")
    assert copy["id"] in [item["id"] for item in found["items"]]


async def test_another_workspace_cannot_duplicate_or_see_the_copy(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    made = await _server(alice)

    status, body, _ = await bob.call("POST", f"/api/things/{made['machine']['id']}/duplicate")
    assert status == 404 and body["detail"]["code"] == "thing.not_found"
    assert (await bob.ok("GET", "/api/things"))["total"] == 0
    count = (await alice.ok("GET", "/api/things"))["total"]
    assert count == 3

    copy = await _duplicate(alice, made["machine"])
    status, _, _ = await bob.call("GET", f"/api/things/{copy['id']}")
    assert status == 404
    assert (await alice.ok("GET", "/api/things"))["total"] == count + 1


async def test_duplicating_nothing_is_404(api_database) -> None:
    alice = await member(api_database, "alice")
    status, body, _ = await alice.call(
        "POST", "/api/things/019f0000-0000-7000-8000-000000000000/duplicate"
    )
    assert status == 404 and body["detail"]["code"] == "thing.not_found"


async def test_copies_made_at_once_on_postgresql_never_share_a_number(
    postgres_schema_database: str,
) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        drill = await alice.thing("Drill")
        for _round in range(3):
            answers = await asyncio.gather(
                *(alice.call("POST", f"/api/things/{drill['id']}/duplicate") for _ in range(4)),
                alice.call("POST", "/api/things", {"name": "Other"}),
            )
            assert all(status == 201 for status, _, _ in answers), answers
        listed = await alice.ok("GET", "/api/things", limit=200)
        assert sorted(item["asset_id"] for item in listed["items"]) == list(range(1, 17))
