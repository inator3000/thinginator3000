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

import pytest
from inator_backend_kit import DiskSpaceGuard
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
    # The split copies photos and the document, the duplicate the photos.
    assert len(stored) > before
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
    split_base = f"/api/things/{split['id']}"
    [document] = (await alice.ok("GET", f"{split_base}/documents"))["items"]
    status, _headers, body = await alice.download(f"{split_base}/documents/{document['id']}/file")
    assert status == 200 and body == PDF
    _launcher_accepts(file_store)


async def test_a_copy_is_its_own_file_on_disk(file_store) -> None:
    from uuid import uuid4

    from app.ports.files import Variant

    workspace, source, target = uuid4(), uuid4(), uuid4()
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
