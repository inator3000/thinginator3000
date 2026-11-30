"""The store a Split or a Duplicate leaves behind is one the runtime launcher
starts on: every copied photo and document is a file of its own (one name),
holding the source's bytes, and outlives the source.

backend-kit's launcher hands the store to the app user with
``prepare_fd_pinned_ownership`` and refuses (``UnsafeRuntimeStorage``) a store
holding a hard-linked file, so a copy made as a link stops the next start.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from inator_backend_kit import DiskSpaceGuard, uuid7
from inator_backend_kit.runtime_launcher import UnsafeRuntimeStorage
from inator_backend_kit.runtime_security import prepare_fd_pinned_ownership

from app.infrastructure.file_store import DiskFileStore, get_file_store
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


def _launcher_accepts(store: DiskFileStore) -> None:
    """The launcher's own check, handing the store to the user running the tests."""

    prepare_fd_pinned_ownership(
        store.root,
        target_uid=os.getuid(),
        target_gid=os.getgid(),
        storage_name="thing-files",
        error_factory=UnsafeRuntimeStorage,
    )


def _stored(store: DiskFileStore) -> list[Path]:
    return sorted(path for path in store.root.rglob("*") if path.is_file())


async def _thing_with_files(alice: Member) -> tuple[dict, dict, list[bytes]]:
    garage = await alice.thing("Garage", is_place=True)
    office = await alice.thing("Office", is_place=True)
    lamp = await alice.thing("Lamp", parent_id=garage["id"], quantity=3)
    base = f"/api/things/{lamp['id']}"
    photos = [image_bytes("red"), image_bytes("blue")]
    for data in photos:
        status, _ = await alice.upload(f"{base}/photos", data, "p.png")
        assert status == 201
    status, _ = await alice.upload(f"{base}/documents", PDF, "manual.pdf", kind="manual")
    assert status == 201
    return lamp, office, photos


async def _photo_files(alice: Member, thing: dict) -> list[bytes]:
    base = f"/api/things/{thing['id']}"
    out = []
    for photo in (await alice.ok("GET", f"{base}/photos"))["items"]:
        status, _headers, body = await alice.download(f"{base}/photos/{photo['id']}/original")
        assert status == 200
        out.append(body)
    return out


async def test_split_and_duplicate_store_copies_of_their_own_the_launcher_accepts(
    api_database, file_store
) -> None:
    alice = await member(api_database, "alice")
    lamp, office, photos = await _thing_with_files(alice)
    before = len(_stored(file_store))

    split = await alice.ok(
        "POST", f"/api/things/{lamp['id']}/move", {"parent_id": office["id"], "quantity": 1}
    )
    copy = await alice.ok("POST", f"/api/things/{lamp['id']}/duplicate")

    stored = _stored(file_store)
    # The split and the duplicate each copy the photos and the document.
    assert len(stored) == 3 * before
    assert [path for path in stored if path.stat().st_nlink != 1] == []
    _launcher_accepts(file_store)
    assert await _photo_files(alice, split) == photos
    assert await _photo_files(alice, copy) == photos


async def test_copies_outlive_the_thing_they_came_from(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    lamp, office, photos = await _thing_with_files(alice)
    split = await alice.ok(
        "POST", f"/api/things/{lamp['id']}/move", {"parent_id": office["id"], "quantity": 1}
    )
    copy = await alice.ok("POST", f"/api/things/{lamp['id']}/duplicate")
    base = f"/api/things/{lamp['id']}"

    for photo in (await alice.ok("GET", f"{base}/photos"))["items"]:
        await alice.ok("DELETE", f"{base}/photos/{photo['id']}")
    await alice.ok("DELETE", base)

    assert await _photo_files(alice, split) == photos
    assert await _photo_files(alice, copy) == photos
    for thing in (split, copy):
        thing_base = f"/api/things/{thing['id']}"
        [document] = (await alice.ok("GET", f"{thing_base}/documents"))["items"]
        status, _headers, body = await alice.download(
            f"{thing_base}/documents/{document['id']}/file"
        )
        assert status == 200 and body == PDF
    _launcher_accepts(file_store)


async def test_a_copy_is_its_own_file_on_disk(file_store) -> None:
    from app.ports.files import Variant

    workspace, source, target = uuid7(), uuid7(), uuid7()
    data = image_bytes("green")
    file_store.write(workspace, source, {Variant.ORIGINAL: data})

    assert file_store.copy(workspace, source, target) is True

    original = file_store.path(workspace, source, Variant.ORIGINAL)
    copied = file_store.path(workspace, target, Variant.ORIGINAL)
    assert copied.read_bytes() == data
    assert original.stat().st_nlink == copied.stat().st_nlink == 1
    assert original.stat().st_ino != copied.stat().st_ino
    assert copied.stat().st_mode & 0o777 == original.stat().st_mode & 0o777
    # No temporary name is left beside it.
    assert sorted(p.name for p in copied.parent.iterdir()) == sorted([original.name, copied.name])
    file_store.remove(workspace, source)
    assert copied.read_bytes() == data


def _stored_ids(store: DiskFileStore) -> set[str]:
    return {UUID(path.name.split(".")[0]).hex for path in _stored(store)}


async def _photo_ids(alice: Member, *things: dict) -> set[str]:
    return {
        UUID(photo["id"]).hex
        for thing in things
        for photo in (await alice.ok("GET", f"/api/things/{thing['id']}/photos"))["items"]
    }


async def _all_file_ids(alice: Member) -> set[str]:
    out = set()
    for thing in (await alice.ok("GET", "/api/things", limit=200))["items"]:
        for kind in ("photos", "documents"):
            listed = await alice.ok("GET", f"/api/things/{thing['id']}/{kind}")
            out |= {UUID(item["id"]).hex for item in listed["items"]}
    return out


async def _copy(alice: Member, lamp: dict, office: dict, how: str) -> dict:
    base = f"/api/things/{lamp['id']}"
    if how == "duplicate":
        return await alice.ok("POST", f"{base}/duplicate")
    return await alice.ok("POST", f"{base}/move", {"parent_id": office["id"], "quantity": 1})


@pytest.mark.parametrize("how", ["duplicate", "split"])
async def test_photos_deleted_or_added_while_the_copies_are_stored(
    api_database, file_store, monkeypatch, how
) -> None:
    """The bytes are copied before the workspace lock: what changes in
    between is what the copy gets, and nothing stored for it is left over."""

    from app.application.things.file_copies import FileCopies

    alice = await member(api_database, "alice")
    lamp, office, photos = await _thing_with_files(alice)
    base = f"/api/things/{lamp['id']}"
    first = (await alice.ok("GET", f"{base}/photos"))["items"][0]
    green = image_bytes("green")
    stage = FileCopies.stage

    async def stage_then_change(self, *args, **kwargs) -> None:
        await stage(self, *args, **kwargs)
        await alice.ok("DELETE", f"{base}/photos/{first['id']}")
        status, _ = await alice.upload(f"{base}/photos", green, "late.png")
        assert status == 201

    monkeypatch.setattr(FileCopies, "stage", stage_then_change)
    copy = await _copy(alice, lamp, office, how)

    assert await _photo_files(alice, copy) == [photos[1], green]
    assert _stored_ids(file_store) == await _all_file_ids(alice)
    _launcher_accepts(file_store)


async def test_a_move_that_is_no_split_by_the_lock_keeps_none_of_its_copies(
    api_database, file_store, monkeypatch
) -> None:
    """3 lamps, 2 to move: a split as it stands, so the copies are stored;
    another split lands first and leaves 2, so the move takes them all."""

    from app.application.things.file_copies import FileCopies

    alice = await member(api_database, "alice")
    lamp, office, _photos = await _thing_with_files(alice)
    base = f"/api/things/{lamp['id']}"
    stage = FileCopies.stage
    calls = []

    async def stage_then_split(self, *args, **kwargs) -> None:
        calls.append(1)
        await stage(self, *args, **kwargs)
        if len(calls) == 1:
            await alice.ok("POST", f"{base}/move", {"parent_id": None, "quantity": 1})

    monkeypatch.setattr(FileCopies, "stage", stage_then_split)
    moved = await alice.ok("POST", f"{base}/move", {"parent_id": office["id"], "quantity": 2})

    assert moved["id"] == lamp["id"] and moved["quantity"] == 2
    assert len(calls) == 2
    assert _stored_ids(file_store) == await _all_file_ids(alice)
    _launcher_accepts(file_store)


async def test_no_transaction_waits_on_postgresql_while_the_copies_are_stored(
    postgres_schema_database: str, tmp_path: Path, monkeypatch
) -> None:
    """The request's read transaction is over before the bytes are copied:
    an open one would hold back vacuum and a migration's ALTER for as long."""

    from sqlalchemy import make_url, text

    from app.application.things.file_copies import FileCopies
    from app.main import app
    from tests.databases import database_bundle

    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    store = DiskFileStore(tmp_path / "thing-files", DiskSpaceGuard(tmp_path, 0))
    app.dependency_overrides[get_file_store] = lambda: store
    try:
        async with database_bundle(
            url.render_as_string(hide_password=False), build_schema=False
        ) as database:
            stage = FileCopies.stage
            open_transactions = []

            async def stage_and_look(self, *args, **kwargs) -> None:
                async with database.engine.connect() as connection:
                    open_transactions.append(
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM pg_stat_activity"
                                " WHERE datname = current_database()"
                                " AND state LIKE 'idle in transaction%'"
                                " AND pid <> pg_backend_pid()"
                            )
                        )
                    )
                await stage(self, *args, **kwargs)

            monkeypatch.setattr(FileCopies, "stage", stage_and_look)
            alice = await member(database, "alice")
            lamp, office, photos = await _thing_with_files(alice)
            split = await _copy(alice, lamp, office, "split")
            copy = await _copy(alice, lamp, office, "duplicate")

            assert open_transactions == [0, 0]
            assert await _photo_files(alice, split) == photos
            assert await _photo_files(alice, copy) == photos
    finally:
        app.dependency_overrides.pop(get_file_store, None)


async def test_moving_all_of_a_thing_stores_no_copies(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    lamp, office, _photos = await _thing_with_files(alice)
    stored = _stored(file_store)

    await alice.ok(
        "POST", f"/api/things/{lamp['id']}/move", {"parent_id": office["id"], "quantity": 3}
    )

    assert _stored(file_store) == stored
