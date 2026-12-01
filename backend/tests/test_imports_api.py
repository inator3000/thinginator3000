"""Importing Homebox's collection export, as an owner sees it through the API.

Every export here is a small synthetic ZIP built by the test. Each test runs
on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its own
PostgreSQL database, with its own file store and archive directory. The
background worker is run by the test (``run_queued_import``) where the app
would run it on its own.
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

import anyio
import pytest
from inator_backend_kit import DiskSpaceGuard
from sqlalchemy import delete, select, update

from app.infrastructure.file_store import DiskFileStore, get_file_store
from app.infrastructure.import_archives import DiskImportArchives, get_import_archives
from app.ports.imports import ImportLimits
from app.transport.dependencies import get_import_limits
from db.models import ThingFile, ThingImport, ThingImportRef, WorkspaceMembership, utc_now
from tests.app_http import app_request, app_request_raw
from tests.files_support import (
    DAMAGED_EXIF,
    PDF,
    UNDECODABLE_FRAME,
    damaged_photo,
    image_bytes,
)
from tests.homebox_support import (
    TYPES,
    attachment,
    entity,
    homebox_zip,
    new_id,
    run_queued_import,
    upload_export,
)
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

MiB = 1024 * 1024


class _Stats:
    def __init__(self, free: int) -> None:
        self.f_bavail = free
        self.f_frsize = 1


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[dict]:
    """The file store and the archives in this test's directory; ``free`` is
    the free space both see, the reserve 1 MiB."""

    from app.main import app

    state = {"free": 10_000 * MiB}
    guard = DiskSpaceGuard(tmp_path, 1 * MiB, statvfs=lambda _path: _Stats(state["free"]))
    store = DiskFileStore(tmp_path / "thing-files", guard)
    archives = DiskImportArchives(tmp_path / "thing-files" / ".imports", guard)
    limits = {
        "max_bytes": 64 * MiB,
        "max_entries": 1000,
        "max_uncompressed_bytes": 256 * MiB,
        # The deployment's defaults.
        "max_json_bytes": 16 * MiB,
        "max_json_containers": 100_000,
        "max_things": 20_000,
    }
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_import_archives] = lambda: archives
    app.dependency_overrides[get_import_limits] = lambda: ImportLimits(**limits)
    try:
        yield {"state": state, "store": store, "archives": archives, "limits": limits}
    finally:
        for provider in (get_file_store, get_import_archives, get_import_limits):
            app.dependency_overrides.pop(provider, None)


async def _upload(alice: Member, data: bytes, name: str = "export.zip"):
    return await upload_export(alice.token, alice.host, data, name)


async def _import(api_database, alice: Member, data: bytes, policy: str = "renumber") -> dict:
    """Upload, start, let the worker run it; the finished import."""

    status, preview = await _upload(alice, data)
    assert status == 201, preview
    started = await alice.ok(
        "POST", f"/api/imports/{preview['id']}/start", {"conflict_policy": policy}
    )
    assert started["status"] == "queued"
    assert await run_queued_import(api_database)
    return await alice.ok("GET", f"/api/imports/{preview['id']}")


async def _all_things(alice: Member) -> list[dict]:
    page = await alice.ok("GET", "/api/things", limit=200)
    return page["items"]


async def _by_name(alice: Member, name: str) -> dict:
    match = [thing for thing in await _all_things(alice) if thing["name"] == name]
    assert len(match) == 1, (name, match)
    return await alice.ok("GET", f"/api/things/{match[0]['id']}")


def _archive_files(storage: dict) -> list[Path]:
    root = storage["archives"].root
    return sorted(path for path in root.rglob("*") if path.is_file()) if root.exists() else []


async def test_an_export_becomes_places_and_things_with_their_details(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Lamp", tags=["Tools"])
    garage = entity("Garage", place=True, asset_id=3)
    shelf = entity("Shelf", place=True, parent=garage["id"], asset_id=4)
    drill = entity(
        "Drill",
        parent=shelf["id"],
        asset_id=7,
        manufacturer="Makita",
        model_number="DHP482",
        serial_number="SN-1",
        quantity=2,
        notes="Keep charged",
        description="Cordless",
        purchase_date="2024-03-02T00:00:00Z",
        purchase_from="Hardware shop",
        purchase_price=129.5,
        warranty_expires="2027-03-02T00:00:00Z",
        warranty_details="Register online",
        lifetime_warranty=1,
        insured=1,
    )
    old_phone = entity(
        "Old phone",
        sold_to="Neighbour",
        sold_date="2025-06-01T00:00:00Z",
        sold_price=40,
        sold_notes="With case",
    )
    attic_box = entity("Attic box", archived=1)
    tags = [{"id": new_id(), "name": "tools"}, {"id": new_id(), "name": "Power"}]
    data = homebox_zip(
        [drill, shelf, garage, old_phone, attic_box],
        tags=tags,
        tag_entities=[
            {"entity_id": drill["id"], "tag_id": tags[0]["id"]},
            {"entity_id": drill["id"], "tag_id": tags[1]["id"]},
        ],
        fields=[
            {"entity_fields": drill["id"], "name": "Voltage", "type": "number", "number_value": 18},
            {"entity_fields": drill["id"], "name": "Colour", "type": "text", "text_value": "Teal"},
            {
                "entity_fields": drill["id"],
                "name": "Brushless",
                "type": "boolean",
                "boolean_value": 1,
            },
        ],
        maintenance=[
            {
                "entity_id": drill["id"],
                "name": "New brushes",
                "description": "Both sides",
                "date": "2025-05-04T00:00:00Z",
                "scheduled_date": "0001-01-01T00:00:00Z",
                "cost": 12.5,
            }
        ],
    )

    status, preview = await _upload(alice, data)
    assert status == 201, preview
    assert preview["status"] == "ready"
    assert preview["preview"]["counts"] == {
        "places": 2,
        "things": 3,
        "photos": 0,
        "documents": 0,
        "tags": 2,
        "maintenance": 1,
        "history": 0,
        # Homebox has no lists.
        "lists": 0,
    }
    # "tools" is the workspace's "Tools" whatever its case.
    assert preview["preview"]["new_tags"] == 1
    # Nothing is imported before the owner starts it.
    assert [thing["name"] for thing in await _all_things(alice)] == ["Lamp"]

    done = await _import_started(api_database, alice, preview["id"])
    assert done["status"] == "done"
    assert (done["done"], done["total"]) == (5, 5)
    assert done["result"]["places"] == 2 and done["result"]["things"] == 3
    assert done["result"]["tags_created"] == 1
    assert done["result"]["maintenance"] == 1
    # What only a Thinginator export brings.
    assert done["result"]["history"] == 0
    assert done["result"]["classes_created"] == done["result"]["classes_matched"] == 0

    garage_out = await _by_name(alice, "Garage")
    shelf_out = await _by_name(alice, "Shelf")
    drill_out = await _by_name(alice, "Drill")
    assert garage_out["is_place"] and garage_out["parent_id"] is None
    assert shelf_out["is_place"] and shelf_out["parent_id"] == garage_out["id"]
    assert not drill_out["is_place"] and drill_out["parent_id"] == shelf_out["id"]
    assert [step["name"] for step in drill_out["path"]] == ["Garage", "Shelf"]
    assert (garage_out["asset_id"], shelf_out["asset_id"], drill_out["asset_id"]) == (3, 4, 7)
    assert drill_out["manufacturer"] == "Makita"
    assert drill_out["model"] == "DHP482"
    assert drill_out["serial_number"] == "SN-1"
    assert drill_out["quantity"] == 2
    assert drill_out["purchased_at"] == "2024-03-02"
    assert drill_out["vendor"] == "Hardware shop"
    assert drill_out["price"] in ("129.50", "129.5", 129.5)
    assert drill_out["currency"] == "EUR"
    assert drill_out["warranty_until"] == "2027-03-02"
    assert drill_out["status"] == "owned"
    assert sorted(tag["name"] if isinstance(tag, dict) else tag for tag in drill_out["tags"]) == [
        "Power",
        "Tools",
    ]
    assert drill_out["notes"] == (
        "Keep charged\n\nCordless\n\nLifetime warranty\nWarranty: Register online\nInsured"
        "\n\nVoltage: 18\nColour: Teal\nBrushless: Yes"
    )
    # Homebox's zero dates are empty.
    assert garage_out["purchased_at"] is None and garage_out["warranty_until"] is None

    phone_out = await _by_name(alice, "Old phone")
    assert phone_out["status"] == "gone"
    assert (
        phone_out["notes"] == "Sold to Neighbour on 2025-06-01 for 40.00 EUR\nSale notes: With case"
    )
    assert (await _by_name(alice, "Attic box"))["status"] == "gone"

    history = await alice.ok("GET", f"/api/things/{drill_out['id']}/events")
    by_type = {event["event_type"]: event for event in history["items"]}
    assert by_type["created"]["payload"]["source"] == "homebox"
    # The entry stands on Homebox's day; the day it came here is in the payload.
    imported_at = datetime.fromisoformat(by_type["created"]["payload"]["imported_at"])
    assert abs(utc_now() - imported_at) < timedelta(minutes=5)
    created_at = datetime.fromisoformat(by_type["created"]["created_at"])
    assert created_at < imported_at - timedelta(days=1)
    assert by_type["created"]["payload"]["parent"] == {
        "id": shelf_out["id"],
        "name": "Shelf",
        "is_place": True,
    }
    # Maintenance is a maintenance entry, not history.
    assert "maintenance" not in by_type
    entries = (await alice.ok("GET", f"/api/things/{drill_out['id']}/maintenance"))["items"]
    assert [
        (e["title"], e["notes"], e["cost"], e["currency"], e["scheduled_on"], e["done_on"])
        for e in entries
    ] == [("New brushes", "Both sides", "12.50", "EUR", None, "2025-05-04")]


async def _import_started(api_database, alice: Member, import_id: str) -> dict:
    await alice.ok("POST", f"/api/imports/{import_id}/start", {})
    assert await run_queued_import(api_database)
    return await alice.ok("GET", f"/api/imports/{import_id}")


async def test_photos_become_photos_and_the_rest_documents_of_their_kind(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    camera = entity("Camera")
    second = attachment(camera, title="back.png")
    cover = attachment(camera, title="front.webp", primary=1)
    manual = attachment(camera, "manual", title="Manual.pdf")
    warranty = attachment(camera, "warranty", title="warranty.jpg")
    receipt = attachment(camera, "receipt", title="receipt.pdf")
    other = attachment(camera, "attachment", title="notes.txt")
    thumb = attachment(camera, "thumbnail", title="front.webp-thumb")
    thumb["entity_attachments"] = None
    files = {
        second["id"]: image_bytes("navy", fmt="PNG"),
        cover["id"]: image_bytes("orange", size=(80, 60), fmt="WEBP"),
        manual["id"]: PDF,
        warranty["id"]: image_bytes("white", fmt="JPEG"),
        receipt["id"]: PDF,
        other["id"]: b"Serial 1234\n",
        thumb["id"]: image_bytes("grey", fmt="WEBP"),
    }
    data = homebox_zip(
        [camera],
        attachments=[second, cover, manual, warranty, receipt, other, thumb],
        files=files,
    )
    status, preview = await _upload(alice, data)
    assert status == 201, preview
    assert preview["preview"]["counts"]["photos"] == 2
    assert preview["preview"]["counts"]["documents"] == 4
    assert preview["preview"]["skipped_thumbnails"] == 1

    done = await _import_started(api_database, alice, preview["id"])
    assert done["result"]["photos"] == 2 and done["result"]["documents"] == 4
    assert done["result"]["files_skipped"] == 0

    camera_out = await _by_name(alice, "Camera")
    photos = (await alice.ok("GET", f"/api/things/{camera_out['id']}/photos"))["items"]
    # Homebox's primary photo is the cover, whatever order the export lists them in.
    assert [(photo["name"], photo["is_cover"]) for photo in photos] == [
        ("front.webp", True),
        ("back.png", False),
    ]
    assert photos[0]["content_type"] == "image/webp"
    assert (photos[0]["width"], photos[0]["height"]) == (80, 60)
    # The order is stored, so a photo added or moved later keeps it.
    async with api_database.session_factory() as db:
        stored = await db.execute(
            select(ThingFile.name, ThingFile.position)
            .where(ThingFile.thing_id == UUID(camera_out["id"]), ThingFile.role == "photo")
            .order_by(ThingFile.position)
        )
        assert list(stored) == [("front.webp", 0), ("back.png", 1)]
    status, _headers, original = await alice.download(photos[0]["original_url"])
    assert status == 200 and original == files[cover["id"]]
    documents = (await alice.ok("GET", f"/api/things/{camera_out['id']}/documents"))["items"]
    assert sorted((doc["name"], doc["kind"], doc["content_type"]) for doc in documents) == [
        ("Manual.pdf", "manual", "application/pdf"),
        ("notes.txt", "other", "text/plain; charset=utf-8"),
        ("receipt.pdf", "receipt", "application/pdf"),
        ("warranty.jpg", "warranty", "image/jpeg"),
    ]
    assert camera_out["cover"] is not None


async def test_a_file_that_is_not_what_it_claims_is_skipped_with_a_warning(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    camera = entity("Camera")
    lens = entity("Lens")
    broken = attachment(camera, title="broken.jpg")
    script = attachment(camera, "manual", title="manual.html")
    good = attachment(lens, title="lens.png")
    data = homebox_zip(
        [camera, lens],
        attachments=[broken, script, good],
        files={
            broken["id"]: b"\xff\xd8\xff\xe0 not really a jpeg",
            script["id"]: b"<html><script>alert(1)</script></html>",
            good["id"]: image_bytes(),
        },
    )
    done = await _import(api_database, alice, data)

    assert done["status"] == "done"
    assert done["result"]["things"] == 2
    assert done["result"]["photos"] == 1
    assert done["result"]["files_skipped"] == 2
    messages = [warning["message"] for warning in done["result"]["warnings"]]
    assert any("broken.jpg" in message and "Camera" in message for message in messages)
    assert any("manual.html" in message for message in messages)
    camera_out = await _by_name(alice, "Camera")
    assert (await alice.ok("GET", f"/api/things/{camera_out['id']}/photos"))["items"] == []
    assert (await alice.ok("GET", f"/api/things/{camera_out['id']}/documents"))["items"] == []
    # Nothing of the skipped files stays on disk: one photo, original and thumbnail.
    stored = [path for path in storage["store"].root.rglob("*.orig")]
    assert len(stored) == 1


def _damaged(data: bytes, name: str) -> bytes:
    """``data`` with the start of one entry's deflate stream overwritten: the
    archive still opens, that entry fails to decompress."""

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        info = archive.getinfo(name)
        assert info.compress_type == zipfile.ZIP_DEFLATED and info.compress_size > 40
        start = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
    out = bytearray(data)
    for at in range(start, start + 12):
        out[at] ^= 0xFF
    return bytes(out)


async def test_a_file_that_fails_to_decompress_is_skipped_and_the_rest_imported(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    first, second, third = entity("First"), entity("Second"), entity("Third")
    manual = attachment(second, "manual", title="manual.txt")
    text = ("An ordinary manual, page after page.\n" * 400).encode()
    data = _damaged(
        homebox_zip([first, second, third], attachments=[manual], files={manual["id"]: text}),
        f"attachments/{manual['id']}",
    )

    done = await _import(api_database, alice, data)

    assert (done["status"], done["done"], done["total"]) == ("done", 3, 3), done
    assert done["result"]["things"] == 3
    assert done["result"]["files_skipped"] == 1
    messages = [warning["message"] for warning in done["result"]["warnings"]]
    assert any("Second" in message and "manual.txt" in message for message in messages)
    assert sorted(thing["name"] for thing in await _all_things(alice)) == [
        "First",
        "Second",
        "Third",
    ]


async def test_a_photo_whose_exif_is_damaged_is_imported(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    lamp = entity("Lamp")
    photo = attachment(lamp, title="lamp.jpg")
    data = homebox_zip(
        [lamp], attachments=[photo], files={photo["id"]: damaged_photo(DAMAGED_EXIF[0])}
    )

    done = await _import(api_database, alice, data)

    assert (done["status"], done["done"], done["total"]) == ("done", 1, 1), done
    assert (done["result"]["photos"], done["result"]["files_skipped"]) == (1, 0)


async def test_a_photo_that_fails_to_decode_is_skipped_and_the_rest_imported(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    first, second, third = entity("First"), entity("Second"), entity("Third")
    photo = attachment(second, title="holiday.jpg")
    data = homebox_zip(
        [first, second, third],
        attachments=[photo],
        files={photo["id"]: damaged_photo(UNDECODABLE_FRAME)},
    )

    done = await _import(api_database, alice, data)

    assert (done["status"], done["done"], done["total"]) == ("done", 3, 3), done
    assert (done["result"]["photos"], done["result"]["files_skipped"]) == (0, 1)
    messages = [warning["message"] for warning in done["result"]["warnings"]]
    assert any("Second" in message and "holiday.jpg" in message for message in messages)
    assert len(await _all_things(alice)) == 3
    assert list(storage["store"].root.rglob("*.orig")) == []


async def test_a_skipped_files_long_title_is_cut_in_the_runs_warnings(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    camera = entity("Camera")
    # Titles of any length come with an archive; each of these is skipped.
    junk = [attachment(camera, title=f"{n}-" + "x" * 80_000 + ".jpg") for n in range(20)]
    data = homebox_zip(
        [camera], attachments=junk, files={item["id"]: b"not a photo" for item in junk}
    )

    done = await _import(api_database, alice, data)

    assert done["status"] == "done"
    assert done["result"]["files_skipped"] == 20
    messages = [warning["message"] for warning in done["result"]["warnings"]]
    assert len(messages) == 20
    for n, message in enumerate(messages):
        # Each still says which file of which Thing, and why.
        assert message.startswith(f"Camera: “{n}-xxx"), message[:40]
        assert message.endswith("not a JPEG, PNG, WebP or AVIF photo, skipped"), message[-60:]
        assert len(message) <= 600
    listed = (await alice.ok("GET", "/api/imports"))["items"]
    assert len(json.dumps(listed)) < 32_000


async def test_a_data_file_that_fails_to_decompress_is_an_invalid_archive(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    data = _damaged(homebox_zip([entity(f"Thing {n}") for n in range(50)]), "entities.json")

    status, body = await _upload(alice, data)

    assert status == 422, body
    assert body["detail"]["code"] == "import.invalid_archive"
    assert _archive_files(storage) == []


async def test_an_archive_of_a_zip_version_not_read_is_an_invalid_archive(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    data = bytearray(homebox_zip([entity("Lamp")]))
    # "Version needed to extract" of the first central directory record: 18.8.
    data[data.index(b"PK\x01\x02") + 6] = 188

    status, body = await _upload(alice, bytes(data))

    assert status == 422, body
    assert body["detail"]["code"] == "import.invalid_archive"
    assert _archive_files(storage) == []


async def test_entries_outside_the_layout_are_ignored_and_never_written(
    api_database, storage, tmp_path
) -> None:
    alice = await member(api_database, "alice")
    lamp = entity("Lamp")
    data = homebox_zip(
        [lamp],
        extra={
            "../escaped.txt": b"outside",
            "/etc/absolute.txt": b"absolute",
            "attachments/../../up.txt": b"up",
            "notes/readme.txt": b"stray",
        },
    )
    status, preview = await _upload(alice, data)
    assert status == 201, preview
    ignored = [w for w in preview["preview"]["warnings"] if w["code"] == "entry_ignored"]
    assert ignored and ignored[0]["count"] == 4
    done = await _import_started(api_database, alice, preview["id"])
    assert done["status"] == "done"
    names = {path.name for path in tmp_path.parent.rglob("*.txt")}
    assert not names & {"escaped.txt", "absolute.txt", "up.txt", "readme.txt"}


async def test_an_archive_that_unpacks_too_far_is_refused(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    storage["limits"]["max_uncompressed_bytes"] = 2 * MiB
    # Three megabytes of zeros deflate to a few kilobytes.
    bomb = homebox_zip([entity("Lamp")], extra={"attachments/padding": b"\0" * (3 * MiB)})
    assert len(bomb) < 64 * 1024
    status, body = await _upload(alice, bomb)
    assert status == 413
    assert body["detail"]["code"] == "import.archive_too_large"

    storage["limits"]["max_uncompressed_bytes"] = 256 * MiB
    storage["limits"]["max_entries"] = 5
    status, body = await _upload(alice, homebox_zip([entity("Lamp")]))
    assert status == 413
    assert body["detail"]["code"] == "import.archive_too_large"
    # A refused archive leaves nothing behind.
    assert _archive_files(storage) == []
    assert (await alice.ok("GET", "/api/imports"))["items"] == []


async def test_something_that_is_not_an_export_is_refused(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    status, body = await _upload(alice, b"PK\x03\x04 truncated")
    assert status == 422 and body["detail"]["code"] == "import.invalid_archive"

    plain = io.BytesIO()
    with zipfile.ZipFile(plain, "w") as archive:
        archive.writestr("photo.jpg", image_bytes(fmt="JPEG"))
    status, body = await _upload(alice, plain.getvalue())
    assert status == 422 and body["detail"]["code"] == "import.invalid_archive"

    future = homebox_zip([entity("Lamp")], manifest={"schemaVersion": 2})
    status, body = await _upload(alice, future)
    assert status == 422 and body["detail"]["code"] == "import.invalid_archive"
    assert _archive_files(storage) == []


async def test_an_attachment_over_the_file_limit_is_skipped(api_database, storage) -> None:
    from app.main import app
    from app.ports.files import FileLimits
    from app.transport.dependencies import get_file_limits

    alice = await member(api_database, "alice")
    camera = entity("Camera")
    big = attachment(camera, title="huge.png")
    small = attachment(camera, title="small.png")
    data = homebox_zip(
        [camera],
        attachments=[big, small],
        files={big["id"]: image_bytes(size=(900, 900)) + b"\0" * 4096, small["id"]: image_bytes()},
    )
    app.dependency_overrides[get_file_limits] = lambda: FileLimits(
        max_bytes=4096, photos_max=20, documents_max=50
    )
    try:
        done = await _import(api_database, alice, data)
    finally:
        app.dependency_overrides.pop(get_file_limits, None)
    assert done["result"]["photos"] == 1
    assert done["result"]["files_skipped"] == 1
    assert any("huge.png" in w["message"] for w in done["result"]["warnings"])


async def test_a_file_that_is_skipped_leaves_its_place_to_the_next(api_database, storage) -> None:
    from app.main import app
    from app.ports.files import FileLimits
    from app.transport.dependencies import get_file_limits

    alice = await member(api_database, "alice")
    camera = entity("Camera")
    broken = attachment(camera, title="broken.png")
    photos = [attachment(camera, title=f"photo {n}.png") for n in range(2)]
    bad_manual = attachment(camera, "manual", title="Not a manual.exe")
    manual = attachment(camera, "manual", title="Manual.pdf")
    data = homebox_zip(
        [camera],
        attachments=[broken, *photos, bad_manual, manual],
        files={
            broken["id"]: b"not an image",
            **{photo["id"]: image_bytes() for photo in photos},
            bad_manual["id"]: b"MZ\x90\x00" * 64,
            manual["id"]: PDF,
        },
    )
    app.dependency_overrides[get_file_limits] = lambda: FileLimits(
        max_bytes=1024 * 1024, photos_max=2, documents_max=1
    )
    try:
        done = await _import(api_database, alice, data)
    finally:
        app.dependency_overrides.pop(get_file_limits, None)

    assert (done["result"]["photos"], done["result"]["documents"]) == (2, 1)
    assert done["result"]["files_skipped"] == 2
    messages = " ".join(w["message"] for w in done["result"]["warnings"])
    assert "broken.png" in messages and "Not a manual.exe" in messages
    assert "over the" not in messages


async def test_taken_asset_ids_get_new_numbers_by_default(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    mine = await alice.thing("My drill", asset_id=2)
    box = entity("Box", place=True, asset_id=2)
    cable = entity("Cable", parent=box["id"], asset_id=5)
    loose = entity("Loose", asset_id=0)
    status, preview = await _upload(alice, homebox_zip([box, cable, loose]))
    assert status == 201
    assert preview["preview"]["asset_id_conflicts"] == 1

    done = await _import_started(api_database, alice, preview["id"])
    assert done["conflict_policy"] == "renumber"
    assert done["result"]["renumbered"] == 1

    # The Thing already there keeps its number; the imported one gets one
    # above every number of the export, so it takes none the export brings.
    assert (await alice.ok("GET", f"/api/things/{mine['id']}"))["asset_id"] == 2
    box_out = await _by_name(alice, "Box")
    cable_out = await _by_name(alice, "Cable")
    loose_out = await _by_name(alice, "Loose")
    assert cable_out["asset_id"] == 5
    assert box_out["asset_id"] > 5
    assert loose_out["asset_id"] not in (None, 2, 5, box_out["asset_id"])
    assert cable_out["parent_id"] == box_out["id"]


async def test_an_import_numbers_past_the_blank_labels_printed(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("My drill", asset_id=2)
    # Blank labels 000-003 to 000-009 printed: no imported Thing takes one of them.
    await alice.ok("POST", "/api/things/asset-ids/issued", {"through": 9})
    taken = entity("Taken", asset_id=2)
    loose = entity("Loose", asset_id=0)
    status, preview = await _upload(alice, homebox_zip([taken, loose]))
    assert status == 201
    await _import_started(api_database, alice, preview["id"])

    assert (await _by_name(alice, "Taken"))["asset_id"] == 10
    assert (await _by_name(alice, "Loose"))["asset_id"] == 11


async def test_a_thing_left_without_a_number_says_so_and_is_not_counted_renumbered(
    api_database, storage
) -> None:
    from app.contracts.asset_ids import MAX_ASSET_ID

    alice = await member(api_database, "alice")
    await alice.thing("My shelf", asset_id=2)
    await alice.thing("The last number", asset_id=MAX_ASSET_ID)

    done = await _import(api_database, alice, homebox_zip([entity("Box", asset_id=2)]))

    assert done["status"] == "done"
    assert (await _by_name(alice, "Box"))["asset_id"] is None
    assert done["result"]["renumbered"] == 0
    (warning,) = [w for w in done["result"]["warnings"] if w["code"] == "asset_id_none_left"]
    assert warning["message"].startswith("Box: ")


async def test_skipping_conflicts_leaves_them_out_and_keeps_their_contents(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("My shelf", asset_id=2)
    garage = entity("Garage", place=True, asset_id=1)
    box = entity("Box", place=True, parent=garage["id"], asset_id=2)
    cable = entity("Cable", parent=box["id"], asset_id=3)
    done = await _import(api_database, alice, homebox_zip([garage, box, cable]), policy="skip")

    assert done["conflict_policy"] == "skip"
    assert done["result"]["skipped_conflicts"] == 1
    names = sorted(thing["name"] for thing in await _all_things(alice))
    assert names == ["Cable", "Garage", "My shelf"]
    # What the skipped box held goes to the nearest imported place above it.
    cable_out = await _by_name(alice, "Cable")
    assert cable_out["parent_id"] == (await _by_name(alice, "Garage"))["id"]


async def test_importing_the_same_export_again_adds_nothing(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    garage = entity("Garage", place=True, asset_id=1)
    lamp = entity("Lamp", parent=garage["id"], asset_id=2)
    photo = attachment(lamp, title="lamp.png")
    data = homebox_zip([garage, lamp], attachments=[photo], files={photo["id"]: image_bytes()})
    first = await _import(api_database, alice, data)
    assert first["result"]["things"] == 1 and first["result"]["places"] == 1

    status, again = await _upload(alice, data)
    assert status == 201
    assert again["preview"]["already_imported"] == 2
    assert again["preview"]["counts"]["things"] == 0
    assert again["preview"]["asset_id_conflicts"] == 0
    second = await _import_started(api_database, alice, again["id"])

    assert second["status"] == "done"
    assert second["result"]["already_imported"] == 2
    assert second["result"]["things"] == 0 and second["result"]["photos"] == 0
    assert sorted(thing["name"] for thing in await _all_things(alice)) == ["Garage", "Lamp"]
    lamp_out = await _by_name(alice, "Lamp")
    assert len((await alice.ok("GET", f"/api/things/{lamp_out['id']}/photos"))["items"]) == 1
    # The finished import's archive is gone; both runs stay listed.
    assert _archive_files(storage) == []
    assert [item["status"] for item in (await alice.ok("GET", "/api/imports"))["items"]] == [
        "done",
        "done",
    ]


class _FailingStore:
    """The test's store, failing the writes of one Thing's photo once."""

    def __init__(self, store: DiskFileStore, fail_on: int) -> None:
        self._store = store
        self._writes = 0
        self._fail_on = fail_on
        self.root = store.root

    def check_free_space(self) -> None:
        self._store.check_free_space()

    def write(self, workspace_id, file_id, contents) -> None:
        self._writes += 1
        if self._writes == self._fail_on:
            raise RuntimeError("disk went away")
        self._store.write(workspace_id, file_id, contents)

    def read(self, workspace_id, file_id, variant):
        return self._store.read(workspace_id, file_id, variant)

    def remove(self, workspace_id, file_id) -> None:
        self._store.remove(workspace_id, file_id)


async def test_a_run_that_stops_carries_on_where_it_stopped(api_database, storage) -> None:
    from app.main import app

    alice = await member(api_database, "alice")
    things = [entity(f"Thing {n}", asset_id=n + 1) for n in range(4)]
    attachments = [attachment(thing, title=f"{thing['name']}.png") for thing in things]
    data = homebox_zip(
        things,
        attachments=attachments,
        files={item["id"]: image_bytes() for item in attachments},
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})

    app.dependency_overrides[get_file_store] = lambda: _FailingStore(storage["store"], 3)
    try:
        assert await run_queued_import(api_database)
    finally:
        app.dependency_overrides[get_file_store] = lambda: storage["store"]
    stopped = await alice.ok("GET", f"/api/imports/{preview['id']}")
    # Two Things committed whole; the third left nothing (no row, no file).
    assert stopped["status"] == "queued"
    assert stopped["done"] == 2
    assert sorted(thing["name"] for thing in await _all_things(alice)) == ["Thing 0", "Thing 1"]
    assert len(list(storage["store"].root.rglob("*.orig"))) == 2

    # Another attempt once the retry is due.
    async with api_database.session_factory() as db:
        await db.execute(update(ThingImport).values(available_at=utc_now()))
        await db.commit()
    assert await run_queued_import(api_database)
    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    assert (done["done"], done["total"]) == (4, 4)
    assert done["result"]["things"] == 4 and done["result"]["photos"] == 4
    assert sorted(thing["name"] for thing in await _all_things(alice)) == [
        f"Thing {n}" for n in range(4)
    ]
    assert len(list(storage["store"].root.rglob("*.orig"))) == 4


async def test_a_run_carrying_on_finds_its_things_by_their_ref_not_their_place(
    api_database, storage, monkeypatch
) -> None:
    from dataclasses import replace

    from app.application.imports import sources
    from app.main import app

    alice = await member(api_database, "alice")
    things = [entity(f"Thing {n}") for n in range(4)]
    attachments = [attachment(thing, title=f"{thing['name']}.png") for thing in things]
    data = homebox_zip(
        things, attachments=attachments, files={a["id"]: image_bytes() for a in attachments}
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})
    app.dependency_overrides[get_file_store] = lambda: _FailingStore(storage["store"], 3)
    try:
        assert await run_queued_import(api_database)
    finally:
        app.dependency_overrides[get_file_store] = lambda: storage["store"]
    stopped = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (stopped["status"], stopped["done"]) == ("queued", 2)

    # The next attempt reads the archive in another order (a deploy between them).
    homebox_source = sources.SOURCES["homebox"]
    opened = homebox_source.open_export

    def open_reversed(*args):
        archive, export = opened(*args)
        export.entities.reverse()
        return archive, export

    monkeypatch.setitem(
        sources.SOURCES, "homebox", replace(homebox_source, open_export=open_reversed)
    )
    async with api_database.session_factory() as db:
        await db.execute(update(ThingImport).values(available_at=utc_now()))
        await db.commit()
    assert await run_queued_import(api_database)

    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    assert sorted(thing["name"] for thing in await _all_things(alice)) == [
        f"Thing {n}" for n in range(4)
    ]
    assert (done["done"], done["total"]) == (4, 4)
    assert done["result"]["things"] == 4 and done["result"]["photos"] == 4
    # All four are this import's own, none found from before.
    assert done["result"]["already_imported"] == 0


async def test_a_thing_skipped_before_carrying_on_stays_skipped_under_another_policy(
    api_database, storage, monkeypatch
) -> None:
    from dataclasses import replace

    from app.application.imports import sources
    from app.main import app

    alice = await member(api_database, "alice")
    await alice.thing("My shelf", asset_id=1)
    things = [entity(f"Thing {n}", asset_id=n + 1) for n in range(4)]
    attachments = [attachment(thing, title=f"{thing['name']}.png") for thing in things]
    data = homebox_zip(
        things, attachments=attachments, files={a["id"]: image_bytes() for a in attachments}
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {"conflict_policy": "skip"})
    # Thing 0 is skipped (its number is taken), Thing 1 imported, Thing 2's photo fails.
    app.dependency_overrides[get_file_store] = lambda: _FailingStore(storage["store"], 2)
    try:
        assert await run_queued_import(api_database)
    finally:
        app.dependency_overrides[get_file_store] = lambda: storage["store"]
    stopped = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (stopped["status"], stopped["done"]) == ("queued", 2)
    assert stopped["result"]["skipped_conflicts"] == 1

    # It carries on renumbering, and reads the archive in another order.
    homebox_source = sources.SOURCES["homebox"]
    opened = homebox_source.open_export

    def open_reversed(*args):
        archive, export = opened(*args)
        export.entities.reverse()
        return archive, export

    monkeypatch.setitem(
        sources.SOURCES, "homebox", replace(homebox_source, open_export=open_reversed)
    )
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingImport).values(status="failed", available_at=None, finished_at=utc_now())
        )
        await db.commit()
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {"conflict_policy": "renumber"})
    assert await run_queued_import(api_database)

    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    result = done["result"]
    # Each Thing of the archive is counted once: the one skipped stays skipped.
    assert (result["skipped_conflicts"], result["things"]) == (1, 3)
    assert (result["already_imported"], result["renumbered"]) == (0, 0)
    assert (done["done"], done["total"]) == (4, 4)
    assert sorted(thing["name"] for thing in await _all_things(alice)) == [
        "My shelf",
        "Thing 1",
        "Thing 2",
        "Thing 3",
    ]


async def test_an_import_stopped_before_it_recorded_its_things_carries_on_after_them(
    api_database, storage
) -> None:
    from app.main import app

    alice = await member(api_database, "alice")
    things = [entity(f"Thing {n}") for n in range(5)]
    attachments = [attachment(thing, title=f"{thing['name']}.png") for thing in things]
    data = homebox_zip(
        things, attachments=attachments, files={a["id"]: image_bytes() for a in attachments}
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})

    async def attempt(fail_on: int | None) -> None:
        async with api_database.session_factory() as db:
            await db.execute(update(ThingImport).values(available_at=utc_now()))
            await db.commit()
        if fail_on is not None:
            app.dependency_overrides[get_file_store] = lambda: _FailingStore(
                storage["store"], fail_on
            )
        try:
            assert await run_queued_import(api_database)
        finally:
            app.dependency_overrides[get_file_store] = lambda: storage["store"]

    await attempt(fail_on=3)
    # As an attempt before the upgrade left it: two done, none recorded.
    async with api_database.session_factory() as db:
        await db.execute(delete(ThingImportRef))
        await db.commit()
    # The first attempt after it stops too, one Thing further on.
    await attempt(fail_on=2)
    stopped = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (stopped["status"], stopped["done"]) == ("queued", 3)
    await attempt(fail_on=None)

    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    assert (done["done"], done["total"]) == (5, 5)
    assert (done["result"]["things"], done["result"]["already_imported"]) == (5, 0)
    assert len(await _all_things(alice)) == 5


@pytest.mark.parametrize(
    "blip",
    [
        ConnectionResetError(104, "reset by peer"),
        ConnectionRefusedError(111, "refused"),
        TimeoutError(),
    ],
)
async def test_a_dropped_connection_stops_a_run_for_a_retry_not_for_good(
    api_database, storage, monkeypatch, blip: OSError
) -> None:
    from app.application.imports import thing_commit

    alice = await member(api_database, "alice")
    status, preview = await _upload(alice, homebox_zip([entity("Lamp"), entity("Desk")]))
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})
    add_thing = thing_commit.add_thing
    calls = []

    async def drops_on_the_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise blip
        return await add_thing(*args, **kwargs)

    monkeypatch.setattr(thing_commit, "add_thing", drops_on_the_second)
    assert await run_queued_import(api_database)
    monkeypatch.undo()

    stopped = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (stopped["status"], stopped["done"]) == ("queued", 1)
    async with api_database.session_factory() as db:
        await db.execute(update(ThingImport).values(available_at=utc_now()))
        await db.commit()
    assert await run_queued_import(api_database)
    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (done["status"], done["done"]) == ("done", 2)


async def test_an_import_lands_only_in_the_callers_workspace(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    status, preview = await _upload(alice, homebox_zip([entity("Alice's lamp")]))
    assert status == 201
    status, body, _ = await bob.call("GET", f"/api/imports/{preview['id']}")
    assert status == 404 and body["detail"]["code"] == "import.not_found"
    status, body, _ = await bob.call("POST", f"/api/imports/{preview['id']}/start", {})
    assert status == 404
    assert (await bob.ok("GET", "/api/imports"))["items"] == []

    await _import_started(api_database, alice, preview["id"])
    assert [thing["name"] for thing in await _all_things(alice)] == ["Alice's lamp"]
    assert await _all_things(bob) == []


async def test_only_owners_import(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    alice_workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    me = await bob.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(
                workspace_id=UUID(alice_workspace), user_id=UUID(me["id"]), role="editor"
            )
        )
        await db.commit()

    headers = {"authorization": f"Bearer {bob.token}", "x-workspace-id": alice_workspace}
    status, body, _ = await app_request(
        "GET", "/api/imports", headers=headers, client_host=bob.host
    )
    assert status == 403 and body["detail"]["code"] == "workspace_read_only"
    status, body = await upload_export(
        bob.token,
        bob.host,
        homebox_zip([entity("Lamp")]),
        headers={"x-workspace-id": alice_workspace},
    )
    assert status == 403
    assert _archive_files(storage) == []


async def test_size_and_disk_limits_answer_with_their_codes(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    data = homebox_zip([entity("Lamp")], extra={"attachments/x": image_bytes(size=(400, 400))})

    storage["limits"]["max_bytes"] = len(data) - 1
    status, body = await _upload(alice, data)
    assert status == 413
    assert body["detail"]["code"] == "import.too_large"
    assert body["detail"]["params"]["max_bytes"] == len(data) - 1

    storage["limits"]["max_bytes"] = 64 * MiB
    # Free space minus the upload would cut into the 1 MiB reserve.
    storage["state"]["free"] = 1 * MiB + len(data) - 1
    status, body = await _upload(alice, data)
    assert status == 507
    assert body["detail"]["code"] == "insufficient_storage"
    assert _archive_files(storage) == []

    storage["state"]["free"] = 10_000 * MiB
    status, body = await _upload(alice, data)
    assert status == 201


async def test_one_import_runs_at_a_time_and_a_pending_one_can_be_discarded(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    status, first = await _upload(alice, homebox_zip([entity("Lamp")]))
    assert status == 201
    await alice.ok("POST", f"/api/imports/{first['id']}/start", {})

    status, body = await _upload(alice, homebox_zip([entity("Chair")]))
    assert status == 409 and body["detail"]["code"] == "import.in_progress"
    status, body, _ = await alice.call("DELETE", f"/api/imports/{first['id']}")
    assert status == 409 and body["detail"]["code"] == "import.in_progress"

    assert await run_queued_import(api_database)
    status, second = await _upload(alice, homebox_zip([entity("Chair")]))
    assert status == 201
    assert len(_archive_files(storage)) == 1
    # Started again once done, it is the finished import, run once.
    again = await alice.ok("POST", f"/api/imports/{first['id']}/start", {})
    assert again["status"] == "done"
    assert not await run_queued_import(api_database)

    await alice.ok("DELETE", f"/api/imports/{second['id']}")
    assert _archive_files(storage) == []
    assert [item["id"] for item in (await alice.ok("GET", "/api/imports"))["items"]] == [
        first["id"]
    ]
    assert [thing["name"] for thing in await _all_things(alice)] == ["Lamp"]


async def test_custom_homebox_types_are_listed_and_their_things_imported_plain(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    server_type = {"id": new_id(), "name": "Server", "is_location": 0}
    spare_type = {"id": new_id(), "name": "Spare", "is_location": 0}
    rack = entity("Rack", entity_type_entities=server_type["id"])
    data = homebox_zip([rack], types=[*TYPES, server_type, spare_type])
    status, preview = await _upload(alice, data)
    assert status == 201
    custom = {
        warning["message"]: warning["count"]
        for warning in preview["preview"]["warnings"]
        if warning["code"] == "custom_type"
    }
    assert custom == {
        "Homebox type “Server” is not carried over: its things are imported as plain things": 1,
        "Homebox type “Spare” is not carried over (no thing uses it)": 0,
    }
    await _import_started(api_database, alice, preview["id"])
    rack_out = await _by_name(alice, "Rack")
    assert not rack_out["is_place"] and rack_out["classes"] == []


async def test_data_files_that_would_parse_into_too_much_memory_are_refused(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    # 64 MiB of empty objects deflate to some 65 KB, pass the archive's limits
    # and would take ~1.7 GiB to parse.
    flood = io.BytesIO()
    with zipfile.ZipFile(flood, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", '{"schemaVersion": 1}')
        archive.writestr("entities.json", "[" + "{}," * (64 * MiB // 3) + "{}]")
    assert len(flood.getvalue()) < 512 * 1024
    status, body = await _upload(alice, flood.getvalue())
    assert status == 413
    assert body["detail"]["code"] == "import.export_too_complex"

    # 299,000 minimal entities: 13 MiB, an 823 KB ZIP, ~255 MiB once read.
    many = io.BytesIO()
    with zipfile.ZipFile(many, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", '{"schemaVersion": 1}')
        rows = ",".join(f'{{"id":"{new_id()}"}}' for _ in range(299_000))
        archive.writestr("entities.json", f"[{rows}]")
    status, body = await _upload(alice, many.getvalue())
    assert status == 413
    assert body["detail"]["code"] == "import.export_too_complex"

    # More Things than one import brings.
    storage["limits"]["max_things"] = 3
    status, body = await _upload(alice, homebox_zip([entity(f"Thing {n}") for n in range(4)]))
    assert status == 413
    assert body["detail"]["params"]["max_things"] == 3
    storage["limits"]["max_things"] = 20_000

    # Within the byte budget, but more objects than the parse may build.
    storage["limits"]["max_json_containers"] = 1000
    status, body = await _upload(alice, homebox_zip([entity(f"Thing {n}") for n in range(1001)]))
    assert status == 413
    assert body["detail"]["code"] == "import.export_too_complex"
    assert _archive_files(storage) == []


async def test_values_beyond_a_things_bounds_are_clamped_and_saved_back_as_they_are(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    huge = entity("Screws", quantity=3_000_000_000)
    wordy = entity("Diary", notes="x" * 30_000)
    tags = [{"id": new_id(), "name": f"tag {n}"} for n in range(40)]
    tagged = entity("Tagged")
    after = entity("After")
    data = homebox_zip(
        [huge, wordy, tagged, after],
        tags=tags,
        tag_entities=[{"entity_id": tagged["id"], "tag_id": tag["id"]} for tag in tags],
        fields=[
            {"entity_fields": after["id"], "name": "Atoms", "type": "number", "number_value": 1e30},
            # A number field holding a JSON boolean has no number.
            {"entity_fields": after["id"], "name": "Volts", "type": "number", "number_value": True},
        ],
    )
    status, preview = await _upload(alice, data)
    assert status == 201, preview
    codes = {warning["code"] for warning in preview["preview"]["warnings"]}
    assert {"quantity_rounded", "text_shortened", "tags_capped"} <= codes
    done = await _import_started(api_database, alice, preview["id"])
    # One odd value never stops the import: the Thing after it comes in too.
    assert done["status"] == "done" and done["result"]["things"] == 4

    screws = await _by_name(alice, "Screws")
    diary = await _by_name(alice, "Diary")
    tagged_out = await _by_name(alice, "Tagged")
    assert screws["quantity"] == 1_000_000
    assert len(diary["notes"]) == 20_000
    assert len(tagged_out["tags"]) == 32
    after_notes = (await _by_name(alice, "After"))["notes"]
    assert "Atoms: 1e+30" in after_notes and "Volts" not in after_notes
    # The owner can save each one back unchanged.
    tag_names = [tag["name"] if isinstance(tag, dict) else tag for tag in tagged_out["tags"]]
    for thing, patch in (
        (screws, {"quantity": screws["quantity"]}),
        (diary, {"notes": diary["notes"]}),
        (tagged_out, {"tags": tag_names}),
    ):
        status, body, _ = await alice.call("PATCH", f"/api/things/{thing['id']}", patch)
        assert status == 200, body


async def test_nesting_too_deep_to_parse_is_not_an_export(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    storage["limits"]["max_json_containers"] = 300_000
    deep = io.BytesIO()
    with zipfile.ZipFile(deep, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", '{"schemaVersion": 1}')
        archive.writestr("entities.json", "[" * 200_000 + "]" * 200_000)
    status, body = await _upload(alice, deep.getvalue())
    assert status == 422
    assert body["detail"]["code"] == "import.invalid_archive"
    assert _archive_files(storage) == []


async def test_nul_characters_in_homebox_texts_are_dropped(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    first = entity("Alpha")
    odd = entity("B\u0000x", notes="line\u0000one", manufacturer="Ma\u0000kita")
    tag = {"id": new_id(), "name": "to\u0000ols"}
    last = entity("Charlie")
    data = homebox_zip(
        [first, odd, last],
        tags=[tag],
        tag_entities=[{"entity_id": odd["id"], "tag_id": tag["id"]}],
        maintenance=[
            {
                "entity_id": odd["id"],
                "name": "Oil\u0000ed",
                "description": "",
                "date": "2025-01-02T00:00:00Z",
                "scheduled_date": "0001-01-01T00:00:00Z",
                "cost": 0,
            }
        ],
    )
    done = await _import(api_database, alice, data)
    assert done["status"] == "done" and done["result"]["things"] == 3
    odd_out = await _by_name(alice, "Bx")
    assert odd_out["notes"] == "lineone" and odd_out["manufacturer"] == "Makita"
    assert [tag["name"] if isinstance(tag, dict) else tag for tag in odd_out["tags"]] == ["tools"]
    entries = await alice.ok("GET", f"/api/things/{odd_out['id']}/maintenance")
    assert [entry["title"] for entry in entries["items"]] == ["Oiled"]
    await _by_name(alice, "Charlie")


async def test_a_hand_edited_export_with_odd_values_still_imports(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    odd_type = {"id": {}, "name": "Broken", "is_location": 0}
    surrogate_type = {"id": new_id(), "name": "T\ud800", "is_location": 0}
    many_types = [
        {"id": new_id(), "name": f"Type {n} " + "y" * 1_000_000 * (n == 0), "is_location": 0}
        for n in range(30)
    ]
    first = entity("Alpha", quantity=10**400)
    fine = {"id": new_id(), "name": "fine"}
    odd = entity("B\ud800x", entity_type_entities=surrogate_type["id"])
    listy = entity("Listy", entity_type_entities=[])
    last = entity("Charlie")
    photo = attachment(last, kind=["photo"], title="weird.png")
    stray = attachment(last, title="stray.png")
    stray["entity_attachments"] = {"id": last["id"]}
    data = homebox_zip(
        [first, odd, listy, last],
        types=[*TYPES, odd_type, surrogate_type, *many_types],
        tags=[fine, {"id": ["x"], "name": "listed id"}],
        tag_entities=[
            {"entity_id": first["id"], "tag_id": []},
            {"entity_id": {"x": 1}, "tag_id": fine["id"]},
        ],
        fields=[
            {"entity_fields": [first["id"]], "name": "Lost", "type": "text", "text_value": "v"}
        ],
        maintenance=[{"entity_id": [1], "name": "Lost", "date": "2025-01-01T00:00:00Z"}],
        attachments=[photo, stray],
        files={photo["id"]: image_bytes(), stray["id"]: image_bytes()},
        manifest={"schemaVersion": 1, "exportedAt": "2026\u0000" + "x" * 1_000_000},
    )
    status, preview = await _upload(alice, data)
    assert status == 201, preview
    assert len(preview["preview"]["exported_at"]) <= 64
    custom = [w for w in preview["preview"]["warnings"] if w["code"] == "custom_type"]
    # Ten named (each name at most 200 characters), the rest in one line.
    assert len(custom) == 11
    assert max(len(warning["message"]) for warning in custom) < 400
    assert custom[-1]["message"].startswith("21 more Homebox types")
    done = await _import_started(api_database, alice, preview["id"])
    assert done["status"] == "done" and done["result"]["things"] == 4
    assert (await _by_name(alice, "B�x"))["name"] == "B�x"
    charlie = await _by_name(alice, "Charlie")
    documents = (await alice.ok("GET", f"/api/things/{charlie['id']}/documents"))["items"]
    assert [(doc["name"], doc["kind"]) for doc in documents] == [("weird.png", "other")]


async def test_the_chosen_currency_prices_purchases_sales_and_maintenance(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("PUT", "/api/settings", {"default_currency": "PLN"})
    kettle = entity("Kettle", purchase_price=1200)
    radio = entity("Radio", sold_to="Neighbour", sold_price=300)
    data = homebox_zip(
        [kettle, radio],
        maintenance=[
            {"entity_id": kettle["id"], "name": "Descale", "cost": 50},
            {
                "entity_id": kettle["id"],
                "name": "Next descale",
                "date": "0001-01-01T00:00:00Z",
                "scheduled_date": "2026-12-01T00:00:00Z",
            },
            {
                "entity_id": kettle["id"],
                "name": "Both days",
                "description": "  ",
                "date": "2025-03-01T00:00:00Z",
                "scheduled_date": "2025-02-20T00:00:00Z",
            },
            {"entity_id": kettle["id"], "name": "", "description": "Filter"},
        ],
    )
    status, preview = await _upload(alice, data)
    assert status == 201 and preview["currency"] is None

    started = await alice.ok("POST", f"/api/imports/{preview['id']}/start", {"currency": "uah"})
    assert started["currency"] == "UAH"
    assert await run_queued_import(api_database)
    assert (await alice.ok("GET", f"/api/imports/{preview['id']}"))["status"] == "done"

    kettle_out = await _by_name(alice, "Kettle")
    assert (kettle_out["price"], kettle_out["currency"]) == ("1200.00", "UAH")
    assert (await _by_name(alice, "Radio"))["notes"] == "Sold to Neighbour for 300.00 UAH"
    listed = await alice.ok("GET", f"/api/things/{kettle_out['id']}/maintenance")
    entries = {
        e["title"]: (e["cost"], e["currency"], e["scheduled_on"], e["done_on"], e["notes"])
        for e in listed["items"]
    }
    assert entries == {
        # Neither day: planned, some day.
        "Descale": ("50.00", "UAH", None, None, None),
        # Planned: for the day it is planned for.
        "Next descale": (None, None, "2026-12-01", None, None),
        # Done on its done day, and it was planned for another one.
        "Both days": (None, None, "2025-02-20", "2025-03-01", None),
        # No name: "Maintenance".
        "Maintenance": (None, None, None, None, "Filter"),
    }
    assert listed["spent"] == []
    # The import writes no history entry for them (History shows the done ones themselves).
    history = await alice.ok("GET", f"/api/things/{kettle_out['id']}/events")
    assert [
        e["event_type"] for e in history["items"] if e["event_type"] != "maintenance_record"
    ] == ["created"]


async def test_an_import_started_without_a_currency_takes_the_workspace_default(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("PUT", "/api/settings", {"default_currency": "CZK"})
    done = await _import(api_database, alice, homebox_zip([entity("Kettle", purchase_price=990)]))
    assert done["currency"] == "CZK"
    assert (await _by_name(alice, "Kettle"))["currency"] == "CZK"

    status, _body, _ = await alice.call(
        "POST", f"/api/imports/{done['id']}/start", {"currency": "CZKK"}
    )
    assert status == 422


async def test_an_import_cannot_start_in_a_currency_that_is_no_iso_code(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    status, preview = await _upload(alice, homebox_zip([entity("Kettle", purchase_price=990)]))
    assert status == 201

    status, body, _ = await alice.call(
        "POST", f"/api/imports/{preview['id']}/start", {"currency": "ZZZ"}
    )
    assert status == 422 and body["detail"][0]["loc"][-1] == "currency", body
    assert (await alice.ok("GET", f"/api/imports/{preview['id']}"))["status"] == preview["status"]
    started = await alice.ok("POST", f"/api/imports/{preview['id']}/start", {"currency": "pln"})
    assert started["currency"] == "PLN"


async def test_tags_given_at_the_start_go_on_every_imported_thing_once(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Lamp", tags=["HomeBox"])
    garage = entity("Garage", place=True)
    drill = entity("Drill", parent=garage["id"])
    tags = [{"id": new_id(), "name": "homebox"}, {"id": new_id(), "name": "Power"}]
    data = homebox_zip(
        [garage, drill],
        tags=tags,
        tag_entities=[
            {"entity_id": drill["id"], "tag_id": tags[0]["id"]},
            {"entity_id": drill["id"], "tag_id": tags[1]["id"]},
        ],
    )
    status, preview = await _upload(alice, data)
    assert status == 201 and preview["tags"] == []
    started = await alice.ok(
        "POST",
        f"/api/imports/{preview['id']}/start",
        {"tags": ["homebox", "From garage", "from GARAGE"]},
    )
    assert started["tags"] == ["homebox", "From garage"]
    assert await run_queued_import(api_database)

    def names(thing: dict) -> list[str]:
        return sorted(tag["name"] if isinstance(tag, dict) else tag for tag in thing["tags"])

    # The workspace's "HomeBox" is reused whatever its case, and a Homebox tag
    # of the same name is not added twice.
    assert names(await _by_name(alice, "Garage")) == ["From garage", "HomeBox"]
    assert names(await _by_name(alice, "Drill")) == ["From garage", "HomeBox", "Power"]
    workspace_tags = await alice.ok("GET", "/api/things/tags")
    assert sorted(tag["name"] for tag in workspace_tags) == [
        "From garage",
        "HomeBox",
        "Power",
    ]

    # The same export again with other tags: what is already there is left alone.
    status, again = await _upload(alice, data)
    assert status == 201 and again["preview"]["already_imported"] == 2
    await alice.ok("POST", f"/api/imports/{again['id']}/start", {"tags": ["second run"]})
    assert await run_queued_import(api_database)
    assert names(await _by_name(alice, "Drill")) == ["From garage", "HomeBox", "Power"]
    assert "second run" not in [tag["name"] for tag in await alice.ok("GET", "/api/things/tags")]


async def test_an_import_started_without_tags_adds_none(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    done = await _import(api_database, alice, homebox_zip([entity("Kettle")]))
    assert done["tags"] == []
    assert (await _by_name(alice, "Kettle"))["tags"] == []


async def _stop_after_two(api_database, alice: Member, storage, start: dict) -> str:
    """Start an import of four priced Things that fails after two; its id."""

    from app.main import app

    things = [entity(f"Thing {n}", purchase_price=100) for n in range(4)]
    attachments = [attachment(thing, title=f"{thing['name']}.png") for thing in things]
    data = homebox_zip(
        things, attachments=attachments, files={a["id"]: image_bytes() for a in attachments}
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", start)
    app.dependency_overrides[get_file_store] = lambda: _FailingStore(storage["store"], 3)
    try:
        assert await run_queued_import(api_database)
    finally:
        app.dependency_overrides[get_file_store] = lambda: storage["store"]
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingImport).values(status="failed", available_at=None, finished_at=utc_now())
        )
        await db.commit()
    stopped = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (stopped["status"], stopped["done"]) == ("failed", 2)
    return preview["id"]


async def test_carrying_on_keeps_the_currency_and_tags_it_started_with(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    import_id = await _stop_after_two(
        api_database, alice, storage, {"currency": "UAH", "tags": ["first"]}
    )
    await alice.ok("PUT", "/api/settings", {"default_currency": "PLN"})

    for change in ({"currency": "USD"}, {"tags": ["second"]}, {"tags": []}):
        status, body, _ = await alice.call("POST", f"/api/imports/{import_id}/start", change)
        assert status == 409, (change, body)
        assert body["detail"]["code"] == "import.run_settings_fixed"
        assert body["detail"]["params"]["destination_id"] == ""
    # The same values, or none, carry on.
    started = await alice.ok(
        "POST", f"/api/imports/{import_id}/start", {"currency": "uah", "tags": ["first"]}
    )
    assert (started["currency"], started["tags"]) == ("UAH", ["first"])
    assert await run_queued_import(api_database)
    assert (await alice.ok("GET", f"/api/imports/{import_id}"))["status"] == "done"
    for n in range(4):
        thing = await _by_name(alice, f"Thing {n}")
        assert thing["currency"] == "UAH", n
        assert [t["name"] if isinstance(t, dict) else t for t in thing["tags"]] == ["first"], n


async def test_carrying_on_without_a_policy_keeps_the_one_it_ran_with(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    import_id = await _stop_after_two(api_database, alice, storage, {"conflict_policy": "skip"})

    started = await alice.ok("POST", f"/api/imports/{import_id}/start", {})

    assert started["conflict_policy"] == "skip"
    assert await run_queued_import(api_database)
    assert (await alice.ok("GET", f"/api/imports/{import_id}"))["conflict_policy"] == "skip"


async def test_a_policy_sent_when_carrying_on_is_the_one_it_carries_on_with(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    import_id = await _stop_after_two(api_database, alice, storage, {"conflict_policy": "skip"})

    started = await alice.ok(
        "POST", f"/api/imports/{import_id}/start", {"conflict_policy": "renumber"}
    )

    assert started["conflict_policy"] == "renumber"


async def test_an_import_stopped_before_currencies_existed_carries_on_in_euro(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    import_id = await _stop_after_two(api_database, alice, storage, {})
    # As the run left it before 0007_currency: imported in euro, nothing stored.
    async with api_database.session_factory() as db:
        await db.execute(update(ThingImport).values(currency=None, tags=None))
        await db.commit()
    await alice.ok("PUT", "/api/settings", {"default_currency": "PLN"})

    started = await alice.ok("POST", f"/api/imports/{import_id}/start", {})
    assert (started["currency"], started["tags"]) == ("EUR", [])
    assert await run_queued_import(api_database)
    assert {(await _by_name(alice, f"Thing {n}"))["currency"] for n in range(4)} == {"EUR"}


async def test_run_tags_that_leave_a_things_own_tags_out_say_so(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    crowded = entity("Crowded")
    own = [{"id": new_id(), "name": f"own {n:02d}"} for n in range(32)]
    data = homebox_zip(
        [crowded, entity("Plain")],
        tags=own,
        tag_entities=[{"entity_id": crowded["id"], "tag_id": tag["id"]} for tag in own],
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {"tags": ["homebox"]})
    assert await run_queued_import(api_database)
    done = await alice.ok("GET", f"/api/imports/{preview['id']}")

    names = [
        t["name"] if isinstance(t, dict) else t for t in (await _by_name(alice, "Crowded"))["tags"]
    ]
    assert len(names) == 32 and "homebox" in names
    warnings = [w for w in done["result"]["warnings"] if w["code"] == "tags_left_out"]
    assert len(warnings) == 1 and warnings[0]["message"].startswith("Crowded: 1 of its own tags")
    assert [
        t["name"] if isinstance(t, dict) else t for t in (await _by_name(alice, "Plain"))["tags"]
    ] == ["homebox"]


def _noise_png(side: int) -> bytes:
    """A photo that does not compress: its thumbnail is as large as it gets."""

    import os

    from PIL import Image

    out = io.BytesIO()
    Image.frombytes("RGB", (side, side), os.urandom(side * side * 3)).save(out, "PNG")
    return out.getvalue()


def _stored_originals(storage: dict) -> list[Path]:
    return list(storage["store"].root.rglob("*.orig"))


async def test_a_file_listed_many_times_is_stored_once(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    camera = entity("Camera")
    lens = entity("Lens")
    photo = attachment(camera, title="camera.png")
    # The same attachment again, for the camera and for another Thing: one
    # entry of the ZIP, listed 40 times.
    again = [dict(photo) for _ in range(20)] + [
        {**photo, "entity_attachments": lens["id"]} for _ in range(19)
    ]
    data = homebox_zip(
        [camera, lens], attachments=[photo, *again], files={photo["id"]: image_bytes()}
    )
    status, preview = await _upload(alice, data)
    assert status == 201, preview
    assert preview["preview"]["counts"]["photos"] == 1
    warnings = {w["code"]: w["count"] for w in preview["preview"]["warnings"]}
    assert warnings["attachment_duplicate"] == 39

    done = await _import_started(api_database, alice, preview["id"])
    assert done["result"]["photos"] == 1
    assert len(_stored_originals(storage)) == 1
    for name, count in (("Camera", 1), ("Lens", 0)):
        thing = await _by_name(alice, name)
        photos = await alice.ok("GET", f"/api/things/{thing['id']}/photos")
        assert len(photos["items"]) == count, name


async def test_an_import_stores_at_most_what_its_archive_may_unpack_to(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    camera = entity("Camera")
    first = attachment(camera, title="first.png")
    second = attachment(camera, title="second.png")
    data = homebox_zip(
        [camera],
        attachments=[first, second],
        files={first["id"]: _noise_png(300), second["id"]: _noise_png(300)},
    )
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        unpacked = sum(info.file_size for info in archive.infolist())
    # The archive passes as it is; the two originals fit, but not with their
    # thumbnails (which the archive does not hold).
    storage["limits"]["max_uncompressed_bytes"] = unpacked
    done = await _import(api_database, alice, data)

    assert done["status"] == "done"
    assert done["result"]["photos"] == 1
    assert done["result"]["files_skipped"] == 1
    assert any(
        "second.png" in w["message"] and "one import may store" in w["message"]
        for w in done["result"]["warnings"]
    )
    on_disk = sum(
        path.stat().st_size for path in storage["store"].root.rglob("*") if path.is_file()
    )
    assert done["result"]["stored_bytes"] == on_disk <= unpacked


def _many_entries_zip(path: Path, count: int, *, claim: int | None = None) -> None:
    """A ZIP of ``count`` empty entries; ``claim`` rewrites the entry count
    its end record declares."""

    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for n in range(count):
            archive.writestr(f"e{n}", b"")
    if claim is not None:
        raw = bytearray(path.read_bytes())
        # The end record is the last 22 bytes (no comment): entries on this
        # disk and in total at offsets 8 and 10.
        raw[-14:-10] = claim.to_bytes(2, "little") * 2
        path.write_bytes(bytes(raw))


@pytest.mark.parametrize("claim", [None, 3], ids=["honest", "understated"])
async def test_too_many_entries_are_refused_before_the_archive_is_indexed(
    tmp_path: Path, claim
) -> None:
    import tracemalloc

    from inator_backend_kit.errors import ApplicationError

    from app.application.imports import homebox

    path = tmp_path / "many.zip"
    # 15,000 records of ~52 bytes: a directory below the 1 KiB-per-entry cap,
    # so the records themselves are counted.
    _many_entries_zip(path, 15_000, claim=claim)
    limits = ImportLimits(
        max_bytes=64 * MiB,
        max_entries=1000,
        max_uncompressed_bytes=256 * MiB,
        max_json_bytes=16 * MiB,
        max_json_containers=100_000,
        max_things=20_000,
    )
    tracemalloc.start()
    try:
        with pytest.raises(ApplicationError) as refused:
            homebox.HomeboxArchive(path, limits)
        _size, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert refused.value.code == "import.archive_too_large"
    # Indexing 15,000 entries costs ~10 MiB of ZipInfo objects; the count
    # reads the ~0.8 MiB directory once.
    assert peak < 3 * MiB, peak


def _rezipped(data: bytes, *, prepend: bytes = b"") -> bytes:
    """The same entries in an archive with a ZIP64 end record (what a writer
    puts there past 65,535 entries), after ``prepend`` (a self-extractor
    stub, say)."""

    out = io.BytesIO()
    limit = zipfile.ZIP_FILECOUNT_LIMIT
    zipfile.ZIP_FILECOUNT_LIMIT = 1
    try:
        with (
            zipfile.ZipFile(io.BytesIO(data)) as source,
            zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target,
        ):
            for info in source.infolist():
                target.writestr(info.filename, source.read(info))
    finally:
        zipfile.ZIP_FILECOUNT_LIMIT = limit
    archive = out.getvalue()
    assert archive[-22 - 20 : -22].startswith(b"PK\x06\x07")  # the ZIP64 locator
    return prepend + archive


@pytest.mark.parametrize("prepend", [b"", b"MZ" * 400], ids=["zip64", "zip64-prepended"])
async def test_a_zip64_export_has_its_entries_counted_exactly(tmp_path: Path, prepend) -> None:
    from inator_backend_kit.errors import ApplicationError

    from app.application.imports import homebox

    path = tmp_path / "export.zip"
    path.write_bytes(_rezipped(homebox_zip([entity("Lamp")]), prepend=prepend))
    with zipfile.ZipFile(path) as archive:
        count = len(archive.infolist())
    limits = {
        "max_bytes": 64 * MiB,
        "max_uncompressed_bytes": 256 * MiB,
        "max_json_bytes": 16 * MiB,
        "max_json_containers": 100_000,
        "max_things": 20_000,
    }
    with homebox.HomeboxArchive(path, ImportLimits(max_entries=count, **limits)) as archive:
        assert "manifest.json" in archive.json_entries
    with pytest.raises(ApplicationError) as refused:
        homebox.HomeboxArchive(path, ImportLimits(max_entries=count - 1, **limits))
    assert refused.value.code == "import.archive_too_large"


async def test_an_upload_waits_for_the_export_slot_only_so_long(
    api_database, storage, monkeypatch
) -> None:
    from app.application.imports import commands, reading

    alice = await member(api_database, "alice")
    monkeypatch.setattr(commands, "EXPORT_SLOT_WAIT_SECONDS", 0.2)
    data = homebox_zip([entity("Lamp")])
    taken, done = anyio.Event(), anyio.Event()

    async def hold_slot() -> None:
        # Another export is being read (another workspace's upload or run).
        async with reading.export_slot():
            taken.set()
            await done.wait()

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(hold_slot)
        await taken.wait()
        try:
            # Without the time box the upload would wait for good.
            with anyio.fail_after(10):
                status, headers, body = await app_request_raw(
                    "POST",
                    "/api/imports/homebox",
                    body=data,
                    content_type="application/zip",
                    headers={"authorization": f"Bearer {alice.token}"},
                    client_host=alice.host,
                )
        finally:
            done.set()
    assert status == 503
    assert json.loads(body)["detail"]["code"] == "import.busy"
    assert dict(headers)["retry-after"] == "60"
    assert _archive_files(storage) == []
    assert (await alice.ok("GET", "/api/imports"))["items"] == []

    status, _preview = await _upload(alice, data)
    assert status == 201


async def test_a_things_files_keep_the_lease_while_they_are_read(
    api_database, storage, monkeypatch
) -> None:
    """Each file of a Thing may take minutes to read and decode: here every
    read stands for 200 s of a 300 s lease, and another worker tries to take
    the import over after each one."""

    from datetime import timedelta

    from app.application.imports import runner

    alice = await member(api_database, "alice")
    camera = entity("Camera")
    photos = [attachment(camera, title=f"{n}.png") for n in range(3)]
    data = homebox_zip(
        [camera], attachments=photos, files={item["id"]: image_bytes() for item in photos}
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})

    taken_over: list[object] = []

    async def read_then_compete(self, attachment, what, entity_):
        data = await original(self, attachment, what, entity_)
        async with api_database.session_factory() as db:
            job = await db.get(ThingImport, UUID(preview["id"]))
            job.lease_expires_at -= timedelta(seconds=200)
            await db.commit()
        async with api_database.session_factory() as db:
            stolen = await runner.QUEUE.claim(db, limit=1)
            taken_over.extend(stolen)
            await db.rollback()
        return data

    original = runner._Run._read
    monkeypatch.setattr(runner._Run, "_read", read_then_compete)
    assert await run_queued_import(api_database)

    assert taken_over == []
    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    assert done["result"]["photos"] == 3


async def test_a_thing_whose_files_stop_part_way_leaves_none_of_them_in_the_store(
    api_database, storage, monkeypatch
) -> None:
    """Another worker takes the import over before the second of a Thing's
    photos is read: this worker stops, and the photo it already wrote (the
    original and its thumbnail) is removed, not left behind without a row."""

    from datetime import timedelta

    from app.application.imports import runner

    alice = await member(api_database, "alice")
    camera = entity("Camera")
    photos = [attachment(camera, title=f"{n}.png") for n in range(2)]
    data = homebox_zip(
        [camera], attachments=photos, files={item["id"]: image_bytes() for item in photos}
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})

    reads: list[str] = []

    async def take_over_before_the_second(self, attachment_, what, entity_):
        if reads:
            assert len(_stored_originals(storage)) == 1
            async with api_database.session_factory() as db:
                job = await db.get(ThingImport, UUID(preview["id"]))
                job.lease_expires_at = utc_now() - timedelta(seconds=1)
                await db.commit()
            async with api_database.session_factory() as db:
                assert await runner.QUEUE.claim(db, limit=1)
                await db.commit()
        reads.append(attachment_.ref)
        return await original(self, attachment_, what, entity_)

    original = runner._Run._read
    monkeypatch.setattr(runner._Run, "_read", take_over_before_the_second)
    assert await run_queued_import(api_database)

    assert len(reads) == 2
    store_root = storage["store"].root
    assert [
        path for path in store_root.rglob("*") if path.is_file() and ".imports" not in path.parts
    ] == []
    assert (await alice.ok("GET", "/api/things"))["items"] == []


async def _post_export(alice: Member, **request) -> tuple[int, dict]:
    status, _headers, body = await app_request_raw(
        "POST",
        "/api/imports/homebox",
        content_type="application/zip",
        client_host=alice.host,
        **request,
    )
    return status, (json.loads(body) if body else {})


async def test_a_streamed_upload_over_the_limit_is_cut_off_and_leaves_nothing(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    storage["limits"]["max_bytes"] = 1 * MiB
    auth = {"authorization": f"Bearer {alice.token}"}
    chunks = [b"\0" * (256 * 1024)] * 8  # 2 MiB

    # No Content-Length (chunked): the limit is counted while it streams.
    status, body = await _post_export(alice, chunks=chunks, headers=auth)
    assert status == 413 and body["detail"]["code"] == "import.too_large"
    assert _archive_files(storage) == []

    # A Content-Length that understates the body.
    status, body = await _post_export(
        alice, chunks=chunks, headers={**auth, "content-length": "1000"}
    )
    assert status == 413 and body["detail"]["code"] == "import.too_large"
    assert _archive_files(storage) == []
    assert (await alice.ok("GET", "/api/imports"))["items"] == []


async def test_a_client_that_goes_away_mid_upload_leaves_nothing(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    auth = {"authorization": f"Bearer {alice.token}"}
    # Over the 1 MiB the archive writer buffers, so part of it reached the disk.
    chunks = [b"PK" + b"\0" * (512 * 1024)] * 3

    try:
        await _post_export(alice, chunks=chunks, then_disconnect=True, headers=auth)
    except Exception:
        pass
    assert _archive_files(storage) == []
    assert (await alice.ok("GET", "/api/imports"))["items"] == []


async def test_a_thing_that_fails_to_commit_leaves_no_files_and_is_redone(
    api_database, storage, monkeypatch
) -> None:
    from app.application.imports import runner

    alice = await member(api_database, "alice")
    things = [entity(f"Thing {n}", asset_id=n + 1) for n in range(2)]
    photos = [attachment(thing, title=f"{thing['name']}.png") for thing in things]
    data = homebox_zip(
        things, attachments=photos, files={item["id"]: image_bytes() for item in photos}
    )
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})

    original = runner._Run._commit_thing
    failed: list[str] = []

    async def fail_once(self, db, entity_, stored, check):
        if entity_.name == "Thing 1" and not failed:
            failed.append(entity_.name)
            # Its photo is in the store by now.
            assert len(_stored_originals(storage)) == 2
            raise RuntimeError("the database went away")
        return await original(self, db, entity_, stored, check)

    monkeypatch.setattr(runner._Run, "_commit_thing", fail_once)
    assert await run_queued_import(api_database)
    stopped = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (stopped["status"], stopped["done"]) == ("queued", 1)
    # Thing 1's photo went with its failed transaction.
    assert len(_stored_originals(storage)) == 1

    async with api_database.session_factory() as db:
        await db.execute(update(ThingImport).values(available_at=utc_now()))
        await db.commit()
    assert await run_queued_import(api_database)
    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done" and done["result"]["photos"] == 2
    assert len(_stored_originals(storage)) == 2


async def test_a_thing_whose_commit_applied_but_failed_to_answer_keeps_its_files(
    api_database_url, api_database, storage, monkeypatch
) -> None:
    """The Thing's transaction committed and the answer was lost: its photo
    row names the stored file, so the file stays, the photo downloads, and
    the next attempt carries on after it instead of importing it again."""

    from inator_backend_kit.file_storage import CommitCheck

    from app.application.imports import runner

    alice = await member(api_database, "alice")
    lamp = entity("Lamp", asset_id=7)
    photo = attachment(lamp, title="lamp.png")
    data = homebox_zip([lamp], attachments=[photo], files={photo["id"]: image_bytes()})
    status, preview = await _upload(alice, data)
    assert status == 201
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})

    original = runner._Run._commit_thing
    judged_by = []
    real_check = CommitCheck.__call__

    async def spying_check(self):
        answer = await real_check(self)
        judged_by.append((self.transaction_id is not None, answer))
        return answer

    async def commit_then_lose_the_answer(self, db, entity_, stored, check):
        await original(self, db, entity_, stored, check)
        raise RuntimeError("the answer to COMMIT was lost")

    monkeypatch.setattr(CommitCheck, "__call__", spying_check)
    monkeypatch.setattr(runner._Run, "_commit_thing", commit_then_lose_the_answer)
    assert await run_queued_import(api_database)
    monkeypatch.undo()
    # PostgreSQL judges by the captured transaction; SQLite by the photo's row.
    assert judged_by == [(api_database_url.startswith("postgresql"), True)]
    assert len(_stored_originals(storage)) == 1

    async with api_database.session_factory() as db:
        await db.execute(update(ThingImport).values(available_at=utc_now()))
        await db.commit()
    assert await run_queued_import(api_database)
    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (done["status"], done["done"]) == ("done", 1)
    [thing] = (await alice.ok("GET", "/api/things", q="Lamp"))["items"]
    [stored_photo] = (await alice.ok("GET", f"/api/things/{thing['id']}/photos"))["items"]
    status, _, body = await alice.download(stored_photo["original_url"])
    assert (status, body) == (200, image_bytes())


async def test_an_upload_whose_commit_applied_but_failed_to_answer_keeps_its_archive(
    api_database_url, api_database, storage, monkeypatch
) -> None:
    """The ready import's row committed and the answer was lost: its archive
    stays, so the import can still start and finish."""

    from inator_backend_kit.file_storage import CommitCheck

    from app.transport.http import import_uploads

    judged_by = []
    real_check = CommitCheck.__call__

    async def spying_check(self):
        answer = await real_check(self)
        judged_by.append((self.transaction_id is not None, answer))
        return answer

    alice = await member(api_database, "alice")
    data = homebox_zip([entity("Shelf", place=True)])
    real_factory = import_uploads.mutation_uow_factory

    class LostAnswer(Exception):
        pass

    def lossy_factory(db):
        factory = real_factory(db)

        def make():
            uow = factory()
            real_commit = uow.commit

            async def commit():
                await real_commit()
                raise LostAnswer

            uow.commit = commit
            return uow

        return make

    monkeypatch.setattr(CommitCheck, "__call__", spying_check)
    monkeypatch.setattr(import_uploads, "mutation_uow_factory", lossy_factory)
    with pytest.raises(LostAnswer):
        await _upload(alice, data)
    monkeypatch.undo()
    # PostgreSQL judges by the captured transaction; SQLite by the import's row.
    assert judged_by == [(api_database_url.startswith("postgresql"), True)]

    [ready] = (await alice.ok("GET", "/api/imports"))["items"]
    assert ready["status"] == "ready"
    await alice.ok("POST", f"/api/imports/{ready['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await alice.ok("GET", f"/api/imports/{ready['id']}")
    assert (done["status"], done["result"]["places"]) == ("done", 1)


async def test_an_asset_id_taken_while_files_are_read_skips_the_thing_and_its_files(
    api_database, storage, monkeypatch
) -> None:
    from app.application.imports import runner

    alice = await member(api_database, "alice")
    lamp = entity("Lamp", asset_id=7)
    photo = attachment(lamp, title="lamp.png")
    data = homebox_zip([lamp], attachments=[photo], files={photo["id"]: image_bytes()})

    original = runner._Run._store_files

    async def store_then_someone_takes_7(self, entity_):
        stored = await original(self, entity_)
        assert len(_stored_originals(storage)) == 1
        await alice.thing("My lamp", asset_id=7)
        return stored

    monkeypatch.setattr(runner._Run, "_store_files", store_then_someone_takes_7)
    done = await _import(api_database, alice, data, policy="skip")

    assert done["status"] == "done"
    assert done["result"]["skipped_conflicts"] == 1
    assert done["result"]["things"] == 0 and done["result"]["photos"] == 0
    assert [thing["name"] for thing in await _all_things(alice)] == ["My lamp"]
    assert _stored_originals(storage) == []
