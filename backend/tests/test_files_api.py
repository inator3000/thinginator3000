"""Photos and documents of a Thing as a client sees them, and what stays on disk.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; each has its own file store directory.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest
from inator_backend_kit import DiskSpaceGuard
from PIL import Image

from app.application.files import media
from app.infrastructure.file_store import DiskFileStore, get_file_store
from app.ports.files import FileLimits
from app.transport.dependencies import get_file_limits
from tests.files_support import (
    DAMAGED_EXIF,
    PDF,
    UNDECODABLE_FRAME,
    damaged_photo,
    image_bytes,
    lossless_jpeg,
    mpo_bytes,
    multiscan_jpeg,
)
from tests.things_support import member

pytestmark = pytest.mark.asyncio


class _Stats:
    def __init__(self, free: int) -> None:
        self.f_bavail = free
        self.f_frsize = 1


@pytest.fixture
def file_store(tmp_path: Path) -> Iterator[DiskFileStore]:
    """The app's file store in this test's own directory, plenty of space."""

    from app.main import app

    root = tmp_path / "thing-files"
    store = DiskFileStore(root, DiskSpaceGuard(tmp_path, 0))
    app.dependency_overrides[get_file_store] = lambda: store
    try:
        yield store
    finally:
        app.dependency_overrides.pop(get_file_store, None)


@pytest.fixture
def file_limits() -> Iterator[dict]:
    """Change the deployment's file limits for one test: ``file_limits.update(...)``."""

    from app.main import app

    values = {"max_bytes": 25 * 1024 * 1024, "photos_max": 20, "documents_max": 50}
    app.dependency_overrides[get_file_limits] = lambda: FileLimits(**values)
    try:
        yield values
    finally:
        app.dependency_overrides.pop(get_file_limits, None)


def _stored(store: DiskFileStore, file_id: str) -> list[Path]:
    """Every object on disk that belongs to this file (original, thumbnail)."""

    return sorted(store.root.glob(f"*/{UUID(file_id).hex}.*"))


def _all_files(store: DiskFileStore) -> list[Path]:
    return sorted(path for path in store.root.rglob("*") if path.is_file())


async def _events(alice, thing_id: str) -> list[str]:
    page = await alice.ok("GET", f"/api/things/{thing_id}/events")
    return [event["event_type"] for event in page["items"]]


async def test_a_photo_round_trips_and_becomes_the_cover(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage")
    drill = await alice.thing("Makita DHP484", parent_id=garage["id"])
    # A phone photo: stored sideways with an EXIF orientation and a GPS tag.
    original = image_bytes("red", (64, 48), "JPEG", exif_orientation=6)

    status, photo = await alice.upload(
        f"/api/things/{drill['id']}/photos", original, "../../etc/IMG_0001.jpg"
    )
    assert status == 201, photo
    assert photo["is_cover"] is True
    assert photo["name"] == "IMG_0001.jpg"
    assert photo["content_type"] == "image/jpeg"
    assert photo["size_bytes"] == len(original)
    assert (photo["width"], photo["height"]) == (48, 64)

    status, headers, body = await alice.download(photo["original_url"])
    assert status == 200
    assert body == original
    assert headers["content-type"] == "image/jpeg"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["content-disposition"].startswith('inline; filename="IMG_0001.jpg"')

    status, headers, body = await alice.download(photo["thumbnail_url"])
    assert status == 200
    assert headers["content-type"] == "image/webp"
    thumbnail = Image.open(BytesIO(body))
    assert thumbnail.format == "WEBP"
    assert thumbnail.size == (48, 64)  # upright
    assert not thumbnail.getexif()  # no orientation, no GPS

    # The cover travels with the Thing in its page, in lists and in places.
    thing = await alice.ok("GET", f"/api/things/{drill['id']}")
    assert thing["cover"]["id"] == photo["id"]
    assert thing["cover"]["thumbnail_url"] == photo["thumbnail_url"]
    assert (thing["photos_count"], thing["documents_count"]) == (1, 0)
    listed = await alice.ok("GET", "/api/things", parent_id=garage["id"])
    assert listed["items"][0]["cover"]["id"] == photo["id"]
    status, garage_photo = await alice.upload(
        f"/api/things/{garage['id']}/photos", image_bytes(), "garage.png"
    )
    assert status == 201
    places = await alice.ok("GET", "/api/places")
    assert places["items"][0]["cover"]["id"] == garage_photo["id"]
    tree = await alice.ok("GET", "/api/places/tree")
    assert tree["items"][0]["cover"]["id"] == garage_photo["id"]
    dashboard = await alice.ok("GET", "/api/dashboard")
    covers = {item["id"]: item["cover"] for item in dashboard["recently_added"]}
    assert covers[drill["id"]]["id"] == photo["id"]

    assert await _events(alice, drill["id"]) == ["photo_added", "created"]
    assert len(_stored(file_store, photo["id"])) == 2


async def test_cover_rules(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Fujifilm X-T5")
    path = f"/api/things/{camera['id']}/photos"
    ids = []
    for color in ("red", "green", "blue"):
        status, photo = await alice.upload(path, image_bytes(color), f"{color}.png")
        assert status == 201
        ids.append(photo["id"])
    red, green, blue = ids

    listed = await alice.ok("GET", path)
    assert [item["id"] for item in listed["items"]] == ids
    assert [item["is_cover"] for item in listed["items"]] == [True, False, False]

    # The chosen photo moves to the front, the others keep their order.
    chosen = await alice.ok("POST", f"{path}/{blue}/cover")
    assert [item["id"] for item in chosen["items"]] == [blue, red, green]
    assert (await alice.ok("GET", f"/api/things/{camera['id']}"))["cover"]["id"] == blue

    reordered = await alice.ok("PUT", f"{path}/order", {"photo_ids": [green, blue, red]})
    assert [item["id"] for item in reordered["items"]] == [green, blue, red]
    assert reordered["items"][0]["is_cover"] is True

    status, body, _ = await alice.call("PUT", f"{path}/order", {"photo_ids": [green, blue]})
    assert status == 422
    assert body["detail"]["code"] == "file.photo_order_mismatch"
    status, body, _ = await alice.call("PUT", f"{path}/order", {"photo_ids": [green, blue, blue]})
    assert status == 422
    # Every photo is there, one of them twice.
    status, body, _ = await alice.call(
        "PUT", f"{path}/order", {"photo_ids": [green, blue, red, blue]}
    )
    assert (status, body["detail"]["code"]) == (422, "file.photo_order_mismatch")

    # Removing the cover makes the next photo the cover.
    await alice.ok("DELETE", f"{path}/{green}")
    assert (await alice.ok("GET", f"/api/things/{camera['id']}"))["cover"]["id"] == blue
    await alice.ok("DELETE", f"{path}/{blue}")
    await alice.ok("DELETE", f"{path}/{red}")
    assert (await alice.ok("GET", f"/api/things/{camera['id']}"))["cover"] is None

    # Newest first: each removal of a cover also records the new cover.
    assert await _events(alice, camera["id"]) == [
        "photo_removed",
        "cover_changed",
        "photo_removed",
        "cover_changed",
        "photo_removed",
        "cover_changed",
        "cover_changed",
        "photo_added",
        "photo_added",
        "photo_added",
        "created",
    ]
    assert _all_files(file_store) == []


async def test_documents_upload_rename_download_delete(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Makita DHP484")
    path = f"/api/things/{drill['id']}/documents"

    status, manual = await alice.upload(path, PDF, "dhp484-manual.pdf", kind="manual")
    assert status == 201, manual
    assert (manual["name"], manual["kind"], manual["content_type"]) == (
        "dhp484-manual.pdf",
        "manual",
        "application/pdf",
    )
    status, receipt = await alice.upload(
        path, "Paid 129 €\n".encode(), "receipt.txt", name="Receipt, Bauhaus"
    )
    assert status == 201, receipt
    assert receipt["content_type"] == "text/plain; charset=utf-8"
    assert receipt["kind"] is None

    listed = await alice.ok("GET", path)
    assert [item["name"] for item in listed["items"]] == ["dhp484-manual.pdf", "Receipt, Bauhaus"]

    renamed = await alice.ok(
        "PATCH", f"{path}/{manual['id']}", {"name": "Garantiekarte", "kind": "warranty"}
    )
    assert (renamed["name"], renamed["kind"]) == ("Garantiekarte", "warranty")
    cleared = await alice.ok("PATCH", f"{path}/{manual['id']}", {"kind": None})
    assert cleared["kind"] is None

    status, headers, body = await alice.download(renamed["download_url"])
    assert status == 200
    assert body == PDF
    assert headers["content-type"] == "application/pdf"
    assert headers["x-content-type-options"] == "nosniff"
    # Saved, never rendered by the API's origin; the name gets its extension back.
    assert headers["content-disposition"].startswith('attachment; filename="Garantiekarte.pdf"')
    status, headers, _ = await alice.download(receipt["download_url"])
    assert "filename*=UTF-8''Receipt%2C%20Bauhaus.txt" in headers["content-disposition"]

    assert (await alice.ok("GET", f"/api/things/{drill['id']}"))["documents_count"] == 2
    await alice.ok("DELETE", f"{path}/{manual['id']}")
    assert _stored(file_store, manual["id"]) == []
    assert len(_stored(file_store, receipt["id"])) == 1
    status, _, _ = await alice.download(manual["download_url"])
    assert status == 404
    assert await _events(alice, drill["id"]) == [
        "document_removed",
        "document_updated",
        "document_updated",
        "document_added",
        "document_added",
        "created",
    ]


SANDBOX_CSP = "default-src 'none'; sandbox"


async def test_every_file_download_is_sandboxed_and_never_sniffed(api_database, file_store) -> None:
    """A photo, its thumbnail and every kind of document come back as the type
    their bytes proved, never markup, with ``nosniff`` and a CSP that sandboxes
    them and loads nothing: opened in a tab of its own (the frontend's object
    URL aside), none of them can run anything in the app's origin."""

    alice = await member(api_database, "alice")
    thing = await alice.thing("Router")
    status, photo = await alice.upload(
        f"/api/things/{thing['id']}/photos", image_bytes(fmt="PNG"), "router.png"
    )
    assert status == 201, photo
    documents = f"/api/things/{thing['id']}/documents"
    uploaded = []
    for data, name in [
        (PDF, "manual.pdf"),
        (image_bytes(fmt="PNG"), "plate.png"),
        (image_bytes(fmt="JPEG"), "receipt.jpg"),
        (b"Password: admin\n", "notes.txt"),
    ]:
        status, document = await alice.upload(documents, data, name)
        assert status == 201, document
        uploaded.append(document["download_url"])

    allowed = {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/webp",
        "text/plain; charset=utf-8",
    }
    for url in [photo["original_url"], photo["thumbnail_url"], *uploaded]:
        status, headers, _ = await alice.download(url)
        assert status == 200, url
        assert headers["content-type"] in allowed, (url, headers["content-type"])
        assert "svg" not in headers["content-type"] and "html" not in headers["content-type"]
        assert headers["x-content-type-options"] == "nosniff", url
        assert headers["content-security-policy"] == SANDBOX_CSP, url


@pytest.mark.parametrize(
    ("route", "data", "name"),
    [
        # HTML and SVG never get in, whatever the name says.
        ("photos", b"<html><script>alert(1)</script></html>", "cat.png"),
        ("photos", PDF, "manual.jpg"),
        ("documents", b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>', "a.pdf"),
        ("documents", b"\x00\x01binary\xff", "notes.txt"),
        ("documents", b"", "empty.pdf"),
    ],
)
async def test_a_file_of_the_wrong_type_is_refused(
    api_database, file_store, route, data, name
) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")

    status, body = await alice.upload(f"/api/things/{thing['id']}/{route}", data, name)
    assert status == 422, body
    assert body["detail"]["code"] == "file.unsupported_type"
    assert _all_files(file_store) == []
    assert (await alice.ok("GET", f"/api/things/{thing['id']}/{route}"))["items"] == []


@pytest.mark.parametrize("name", DAMAGED_EXIF)
async def test_a_photo_whose_exif_is_damaged_is_kept_upright(
    api_database, file_store, name
) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")

    status, photo = await alice.upload(
        f"/api/things/{thing['id']}/photos", damaged_photo(name), name
    )
    assert status == 201, photo
    assert (photo["width"], photo["height"]) == (48, 64)
    items = (await alice.ok("GET", f"/api/things/{thing['id']}/photos"))["items"]
    assert [item["id"] for item in items] == [photo["id"]]


async def test_a_photo_that_fails_to_decode_is_refused_as_a_photo_and_kept_as_a_document(
    api_database, file_store, caplog
) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    name, data = UNDECODABLE_FRAME, damaged_photo(UNDECODABLE_FRAME)

    with caplog.at_level(logging.WARNING):
        status, body = await alice.upload(f"/api/things/{thing['id']}/photos", data, name)
    assert status == 422, body
    assert body["detail"]["code"] == "file.unsupported_type"
    # Refused for an error a fault could raise too: the cause is in the log.
    assert any(
        record.levelno >= logging.WARNING and "RuntimeError" in record.getMessage()
        for record in caplog.records
    ), caplog.records
    assert (await alice.ok("GET", f"/api/things/{thing['id']}/photos"))["items"] == []
    assert _all_files(file_store) == []
    # The same bytes as a document are stored as they are, as before.
    status, body = await alice.upload(f"/api/things/{thing['id']}/documents", data, name)
    assert status == 201, body


async def test_upload_without_a_file_is_refused(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    status, body, _ = await alice.call("POST", f"/api/things/{thing['id']}/photos", {"x": 1})
    assert status == 422
    assert body["detail"]["code"] == "file.missing"


async def test_a_file_above_the_size_limit_is_refused(
    api_database, file_store, file_limits
) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    photo = image_bytes(size=(256, 256))
    file_limits["max_bytes"] = len(photo) - 1

    status, body = await alice.upload(f"/api/things/{thing['id']}/photos", photo, "big.png")
    assert status == 413
    assert body["detail"]["code"] == "file.too_large"
    assert body["detail"]["params"] == {"max_bytes": len(photo) - 1}
    assert _all_files(file_store) == []


async def test_a_thing_holds_a_limited_number_of_photos(
    api_database, file_store, file_limits
) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    file_limits["photos_max"] = 2
    path = f"/api/things/{thing['id']}/photos"
    for _ in range(2):
        assert (await alice.upload(path, image_bytes(), "a.png"))[0] == 201
    status, body = await alice.upload(path, image_bytes(), "a.png")
    assert status == 409
    assert body["detail"]["code"] == "file.limit_reached"
    assert len(_all_files(file_store)) == 4  # two originals, two thumbnails


async def test_a_full_disk_refuses_uploads_with_507(api_database, tmp_path) -> None:
    from app.main import app

    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    # 100 MiB free against a 512 MiB reserve.
    guard = DiskSpaceGuard(tmp_path, 512 * 1024 * 1024, statvfs=lambda _: _Stats(100 * 1024**2))
    store = DiskFileStore(tmp_path / "thing-files", guard)
    app.dependency_overrides[get_file_store] = lambda: store
    try:
        for route, data in (("photos", image_bytes()), ("documents", PDF)):
            status, body = await alice.upload(f"/api/things/{thing['id']}/{route}", data, "x")
            assert status == 507, body
            assert body["detail"]["code"] == "insufficient_storage"
        # Reads keep working.
        assert (await alice.ok("GET", f"/api/things/{thing['id']}/photos"))["items"] == []
    finally:
        app.dependency_overrides.pop(get_file_store, None)
    assert _all_files(store) == []


async def test_another_workspaces_thing_takes_no_files(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    lamp = await alice.thing("Lamp")
    status, photo = await alice.upload(f"/api/things/{lamp['id']}/photos", image_bytes(), "a.png")
    assert status == 201

    for route, data in (("photos", image_bytes()), ("documents", PDF)):
        status, body = await bob.upload(f"/api/things/{lamp['id']}/{route}", data, "b.png")
        assert status == 404, body
        assert body["detail"]["code"] == "thing.not_found"
    for url in (photo["original_url"], photo["thumbnail_url"]):
        status, _, body = await bob.download(url)
        assert status == 404
        assert body != image_bytes()
    listed = await alice.ok("GET", f"/api/things/{lamp['id']}/photos")
    assert [item["id"] for item in listed["items"]] == [photo["id"]]
    assert len(_all_files(file_store)) == 2


async def test_deleting_things_removes_their_files(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    box = await alice.thing("Cables box")
    hub = await alice.thing("USB hub", parent_id=box["id"])
    cable = await alice.thing("USB-C cable", parent_id=hub["id"])
    lamp = await alice.thing("Lamp")

    async def add(thing):
        _, photo = await alice.upload(f"/api/things/{thing['id']}/photos", image_bytes(), "p.png")
        _, document = await alice.upload(f"/api/things/{thing['id']}/documents", PDF, "d.pdf")
        return [photo["id"], document["id"]]

    box_files, hub_files, cable_files, lamp_files = [await add(t) for t in (box, hub, cable, lamp)]

    # Moving the children up keeps their files; the deleted Thing's go.
    await alice.ok("DELETE", f"/api/things/{box['id']}", children="move_to_parent")
    assert all(_stored(file_store, file_id) == [] for file_id in box_files)
    assert all(_stored(file_store, file_id) for file_id in hub_files + cable_files)

    # A subtree delete removes every file below it.
    await alice.ok("DELETE", f"/api/things/{hub['id']}", children="delete_subtree")
    assert all(_stored(file_store, file_id) == [] for file_id in hub_files + cable_files)
    # Only the untouched lamp's photo (original + thumbnail) and document remain.
    lamp_hexes = {UUID(file_id).hex for file_id in lamp_files}
    remaining = _all_files(file_store)
    assert len(remaining) == 3
    assert {path.name.split(".")[0] for path in remaining} == lamp_hexes


async def test_a_failed_commit_leaves_no_file_behind(api_database, file_store, monkeypatch) -> None:
    from app.transport.http import file_uploads as files_routes

    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    real_factory = files_routes.mutation_uow_factory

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

    monkeypatch.setattr(files_routes, "mutation_uow_factory", failing_factory)
    for route, data in (("photos", image_bytes()), ("documents", PDF)):
        with pytest.raises(FailingCommit):
            await alice.upload(f"/api/things/{lamp['id']}/{route}", data, "x.png")
    monkeypatch.undo()

    assert _all_files(file_store) == []
    for route in ("photos", "documents"):
        assert (await alice.ok("GET", f"/api/things/{lamp['id']}/{route}"))["items"] == []
    assert await _events(alice, lamp["id"]) == ["created"]


async def test_a_commit_that_applied_but_failed_to_answer_keeps_its_files(
    api_database_url, api_database, file_store, monkeypatch
) -> None:
    """The database applied the commit and the answer was lost (a dropped
    connection, a cancellation): the row names the file, so the bytes stay
    and the photo still downloads. On PostgreSQL the answer comes from the
    transaction's status, which also covers a COMMIT still being applied
    (a row check would not see that row yet)."""

    from inator_backend_kit.file_storage import CommitCheck

    from app.transport.http import file_uploads as files_routes

    judged_by = []
    real_check = CommitCheck.__call__

    async def spying_check(self):
        answer = await real_check(self)
        judged_by.append((self.transaction_id is not None, answer))
        return answer

    monkeypatch.setattr(CommitCheck, "__call__", spying_check)

    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    real_factory = files_routes.mutation_uow_factory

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

    monkeypatch.setattr(files_routes, "mutation_uow_factory", lossy_factory)
    for route, data, name in (("photos", image_bytes(), "lamp.png"), ("documents", PDF, "m.pdf")):
        with pytest.raises(LostAnswer):
            await alice.upload(f"/api/things/{lamp['id']}/{route}", data, name)
    monkeypatch.undo()
    on_postgres = api_database_url.startswith("postgresql")
    # PostgreSQL: by the captured transaction; SQLite has no status, the row decides.
    assert judged_by == [(on_postgres, True)] * 2

    [photo] = (await alice.ok("GET", f"/api/things/{lamp['id']}/photos"))["items"]
    assert len(_stored(file_store, photo["id"])) == 2
    status, _, body = await alice.download(photo["original_url"])
    assert (status, body) == (200, image_bytes())
    [document] = (await alice.ok("GET", f"/api/things/{lamp['id']}/documents"))["items"]
    status, _, body = await alice.download(document["download_url"])
    assert (status, body) == (200, PDF)


async def test_photos_are_cached_for_good_and_documents_never(api_database, file_store) -> None:
    """A photo's bytes never change under its id: the browser keeps it and a
    revalidation is a 304. A document is never kept on the device."""

    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    status, photo = await alice.upload(f"/api/things/{lamp['id']}/photos", image_bytes(), "a.png")
    assert status == 201
    status, document = await alice.upload(f"/api/things/{lamp['id']}/documents", PDF, "m.pdf")
    assert status == 201

    tags = set()
    for url in (photo["original_url"], photo["thumbnail_url"]):
        status, headers, body = await alice.download(url)
        assert status == 200 and body
        assert headers["cache-control"] == "private, max-age=31536000, immutable"
        assert headers["content-length"] == str(len(body))
        tags.add(headers["etag"])
        status, again, body = await alice.download(url, {"if-none-match": headers["etag"]})
        assert (status, body) == (304, b"")
        assert again["etag"] == headers["etag"]
    assert len(tags) == 2  # the original and the thumbnail are different bytes

    status, headers, body = await alice.download(document["download_url"])
    assert (status, body) == (200, PDF)
    assert headers["cache-control"] == "private, no-store"
    assert "etag" not in headers


async def test_photos_are_decoded_within_a_pixel_budget(
    api_database, file_store, monkeypatch
) -> None:
    """A PNG decodes whole and is held to the budget; a baseline JPEG decodes
    at thumbnail scale, so the same size passes; a progressive one does not
    (the memory bound of one upload)."""

    alice = await member(api_database, "alice")
    thing = await alice.thing("Camera")
    monkeypatch.setitem(media.MAX_DECODED_PIXELS, "PNG", 4_000_000)
    monkeypatch.setitem(media.MAX_DECODED_PIXELS, "JPEG", 4_000_000)
    path = f"/api/things/{thing['id']}/photos"

    status, body = await alice.upload(path, image_bytes(size=(2400, 1800)), "big.png")
    assert status == 422, body
    assert body["detail"]["code"] == "file.unsupported_type"

    # 12 MP: decoded at 1/2 scale (2000×1500, 3 MP) for its thumbnail.
    big = image_bytes(size=(4000, 3000), fmt="JPEG")
    status, photo = await alice.upload(path, big, "big.jpg")
    assert status == 201, photo
    assert (photo["width"], photo["height"]) == (4000, 3000)
    _, _, thumbnail = await alice.download(photo["thumbnail_url"])
    assert Image.open(BytesIO(thumbnail)).size == (480, 360)

    # A JPEG whose first scan carries fewer components than the frame (a
    # progressive one, a baseline one with a scan per component) buffers its
    # coefficients at full size: its declared size counts.
    progressive = BytesIO()
    Image.new("RGB", (4000, 3000), "teal").save(progressive, "JPEG", progressive=True)
    for name, data in (
        ("progressive.jpg", progressive.getvalue()),
        ("multiscan.jpg", multiscan_jpeg(4000, 3000)),
    ):
        status, body = await alice.upload(path, data, name)
        assert status == 422, (name, body)
        assert body["detail"]["code"] == "file.unsupported_type"
    status, small = await alice.upload(path, multiscan_jpeg(1600, 1200), "small.jpg")
    assert status == 201, small

    # A lossless JPEG is never decoded: libjpeg would ignore the reduced scale.
    status, body = await alice.upload(path, lossless_jpeg(4000, 3000), "lossless.jpg")
    assert status == 422, body
    assert body["detail"]["code"] == "file.unsupported_type"

    # A scan marker inside an APP segment (an EXIF thumbnail's) is not the image's.
    fake_scan = b"\xff\xe1\x00\x0aExif\xff\xda\x01\x01"
    status, photo = await alice.upload(path, big[:2] + fake_scan + big[2:], "app1.jpg")
    assert status == 201, photo


@pytest.mark.parametrize("route", ["photos", "documents"])
async def test_an_upload_racing_a_subtree_delete_leaves_no_file(
    api_database_url, api_database, file_store, monkeypatch, route
) -> None:
    """The upload commits under the tree lock the subtree delete holds: an
    upload into the subtree that started before the delete committed answers
    404 and removes what it wrote, instead of committing a row the delete's
    cascade then drops with its files left on disk. PostgreSQL only (SQLite
    renders no row lock)."""

    import asyncio

    from app.application.things import commands as thing_commands

    if not api_database_url.startswith("postgresql"):
        pytest.skip("the tree lock is a PostgreSQL row lock")
    alice = await member(api_database, "alice")
    box = await alice.thing("Cables box")
    hub = await alice.thing("USB hub", parent_id=box["id"])

    reading = asyncio.Event()
    real_file_ids_of = thing_commands.file_ids_of

    async def slow_file_ids_of(db, workspace_id, thing_ids):
        found = await real_file_ids_of(db, workspace_id, thing_ids)
        reading.set()
        await asyncio.sleep(0.5)  # the delete holds the lock a while longer
        return found

    monkeypatch.setattr(thing_commands, "file_ids_of", slow_file_ids_of)
    data = image_bytes() if route == "photos" else PDF

    async def upload_once_the_delete_holds_the_lock():
        await reading.wait()
        return await alice.upload(f"/api/things/{hub['id']}/{route}", data, "late.png")

    deleted, (status, body) = await asyncio.gather(
        alice.ok("DELETE", f"/api/things/{box['id']}", children="delete_subtree"),
        upload_once_the_delete_holds_the_lock(),
    )
    assert deleted["deleted_descendants"] == 1
    assert status == 404, body
    assert _all_files(file_store) == []


async def test_a_jpeg_with_a_preview_frame_is_a_jpeg(api_database, file_store) -> None:
    """Cameras embed a preview image in an MP index: Pillow reads it as MPO."""

    alice = await member(api_database, "alice")
    thing = await alice.thing("Camera")
    data = mpo_bytes()

    status, photo = await alice.upload(f"/api/things/{thing['id']}/photos", data, "dsc.jpg")
    assert status == 201, photo
    assert (photo["content_type"], photo["width"], photo["height"]) == ("image/jpeg", 1200, 900)
    status, document = await alice.upload(f"/api/things/{thing['id']}/documents", data, "a.jpg")
    assert status == 201, document
    assert document["content_type"] == "image/jpeg"


class _SlowDecoder:
    """The app's photo decoder, each decode held until ``release`` is set;
    counts how many run at once."""

    def __init__(self, real) -> None:
        import threading

        self._real = real
        self._lock = threading.Lock()
        self.release = threading.Event()
        self.running = 0
        self.started = 0
        self.most_at_once = 0

    def __getattr__(self, name: str):
        return getattr(self._real, name)

    def decode(self, data, *args, **kwargs):
        with self._lock:
            self.running += 1
            self.started += 1
            self.most_at_once = max(self.most_at_once, self.running)
        try:
            self.release.wait(10)
            return self._real.decode(data, *args, **kwargs)
        finally:
            with self._lock:
                self.running -= 1


async def _until(condition, seconds: float = 5) -> None:
    import anyio

    with anyio.fail_after(seconds):
        while not condition():
            await anyio.sleep(0.01)


async def test_photos_waiting_to_be_decoded_hold_no_worker_thread(
    api_database, file_store, monkeypatch
) -> None:
    import anyio

    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    status, first = await alice.upload(
        f"/api/things/{lamp['id']}/photos", image_bytes(), "first.png"
    )
    assert status == 201
    # Three worker threads for every ``to_thread`` call (40 in production).
    monkeypatch.setattr(anyio.to_thread.current_default_thread_limiter(), "total_tokens", 3)
    slow = _SlowDecoder(media.DECODER)
    monkeypatch.setattr(media, "DECODER", slow)

    statuses: list[int] = []

    async def add(n: int) -> None:
        status, _photo = await alice.upload(
            f"/api/things/{lamp['id']}/photos", image_bytes(), f"{n}.png"
        )
        statuses.append(status)

    try:
        async with anyio.create_task_group() as tasks:
            for n in range(3):
                tasks.start_soon(add, n)
            await _until(lambda: slow.started == 1)
            await anyio.sleep(0.2)  # the other two queue for the decode
            # A download still gets a thread while three photos are in line.
            with anyio.fail_after(5):
                status, _headers, body = await alice.download(first["original_url"])
            assert status == 200 and body
            slow.release.set()
    finally:
        slow.release.set()
    assert statuses == [201, 201, 201]
    assert slow.most_at_once == 1


async def test_uploads_beyond_the_process_slots_are_refused_with_retry_after(
    api_database, file_store, monkeypatch
) -> None:
    import json
    import weakref

    import anyio

    from app.application.files import commands
    from tests.app_http import app_request_raw
    from tests.files_support import multipart

    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    monkeypatch.setattr(commands, "UPLOAD_SLOTS", 2)
    monkeypatch.setattr(commands, "UPLOAD_SLOT_WAIT_SECONDS", 0.2)
    monkeypatch.setattr(commands, "_UPLOAD_SLOTS", weakref.WeakKeyDictionary())
    slow = _SlowDecoder(media.DECODER)
    monkeypatch.setattr(media, "DECODER", slow)

    statuses: list[int] = []

    async def add(n: int) -> None:
        status, _photo = await alice.upload(
            f"/api/things/{lamp['id']}/photos", image_bytes(), f"{n}.png"
        )
        statuses.append(status)

    async def document() -> tuple[int, dict[str, str], dict]:
        body, content_type = multipart(PDF, "manual.pdf")
        status, headers, response = await app_request_raw(
            "POST",
            f"/api/things/{lamp['id']}/documents",
            body=body,
            content_type=content_type,
            headers={"authorization": f"Bearer {alice.token}"},
            client_host=alice.host,
        )
        return status, {k.lower(): v for k, v in headers}, json.loads(response)

    try:
        async with anyio.create_task_group() as tasks:
            for n in range(2):
                tasks.start_soon(add, n)
            await _until(lambda: slow.started == 1)
            await anyio.sleep(0.1)
            # Two bodies are held (one decoding, one in line): a third, even a
            # document that needs no decode, waits and is told to come back.
            status, headers, body = await document()
            assert status == 503, body
            assert body["detail"]["code"] == "file.uploads_busy"
            assert headers["retry-after"] == "10"
            slow.release.set()
    finally:
        slow.release.set()
    assert statuses == [201, 201]
    status, _headers, body = await document()
    assert status == 201, body
