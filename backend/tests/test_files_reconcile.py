"""The operator's file check (``scripts.files_reconcile``) on a real store and
database: what it reports, what ``--delete`` removes, what it never touches."""

from __future__ import annotations

import io
import os
import time
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from inator_backend_kit import DiskSpaceGuard
from inator_backend_kit.file_reconcile import reconcile_cli

from app.infrastructure.file_store import DiskFileStore, get_file_store
from app.infrastructure.import_archives import DiskImportArchives, get_import_archives
from app.ports.files import Variant
from scripts.files_reconcile import targets
from tests.files_support import PDF, image_bytes
from tests.homebox_support import entity, homebox_zip, upload_export
from tests.things_support import member

pytestmark = pytest.mark.asyncio


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[tuple[DiskFileStore, DiskImportArchives]]:
    from app.main import app

    guard = DiskSpaceGuard(tmp_path, 0)
    store = DiskFileStore(tmp_path / "thing-files", guard)
    archives = DiskImportArchives(tmp_path / "thing-files" / ".imports", guard)
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_import_archives] = lambda: archives
    try:
        yield store, archives
    finally:
        app.dependency_overrides.pop(get_file_store, None)
        app.dependency_overrides.pop(get_import_archives, None)


def _age(path: Path, hours: float = 2) -> None:
    then = time.time() - hours * 3600
    os.utime(path, (then, then))


def _tree(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*") if path.is_file())


async def _check(api_database, root: Path, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    status = await reconcile_cli(list(argv), targets(api_database.session_factory, root), out=out)
    return status, out.getvalue()


async def test_the_check_reports_drift_and_delete_removes_only_old_orphans(
    api_database, storage
) -> None:
    store, archives = storage
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    status, photo = await alice.upload(f"/api/things/{lamp['id']}/photos", image_bytes(), "a.png")
    assert status == 201
    status, manual = await alice.upload(f"/api/things/{lamp['id']}/documents", PDF, "m.pdf")
    assert status == 201
    status, preview = await upload_export(
        alice.token, alice.host, homebox_zip([entity("Shelf", place=True)])
    )
    assert status == 201, preview
    [workspace_dir] = [path for path in store.root.iterdir() if not path.name.startswith(".")]
    workspace_id = UUID(hex=workspace_dir.name)
    # The preview a public link made of the photo is the photo's, not drift.
    store.write(workspace_id, UUID(photo["id"]), {Variant.PREVIEW: b"p"})
    for path in _tree(store.root):
        _age(path)

    # Drift: bytes a crash left without a row, a fresh upload still committing,
    # an interrupted write, an archive of a forgotten import, and a document
    # whose file a partial restore lost.
    orphan = uuid4()
    store.write(
        workspace_id,
        orphan,
        {Variant.ORIGINAL: b"x", Variant.THUMBNAIL: b"y", Variant.PREVIEW: b"z"},
    )
    for variant in Variant:
        _age(store.path(workspace_id, orphan, variant))
    in_flight = uuid4()
    store.write(workspace_id, in_flight, {Variant.ORIGINAL: b"x"})
    leftover = workspace_dir / f".{orphan.hex}.orig.{'ab' * 8}.tmp"
    leftover.write_bytes(b"half")
    _age(leftover)
    forgotten = archives.path(workspace_id, uuid4())
    forgotten.write_bytes(b"PK")
    _age(forgotten)
    lost = store.path(workspace_id, UUID(manual["id"]), Variant.ORIGINAL)
    lost.unlink()
    before = _tree(store.root)

    status, report = await _check(api_database, store.root)
    assert status == 1
    assert "thing-files" in report and "imports" in report
    assert "unreferenced files: 3" in report  # the orphan's original, thumbnail and preview
    assert "stale temporary files: 1" in report
    assert "rows whose file is missing: 1" in report
    assert str(lost) in report
    assert str(forgotten) in report
    assert _tree(store.root) == before

    status, report = await _check(api_database, store.root, "--delete")
    assert status == 1  # the lost document is still to be restored
    removed = set(before) - set(_tree(store.root))
    assert removed == {
        store.path(workspace_id, orphan, Variant.ORIGINAL),
        store.path(workspace_id, orphan, Variant.THUMBNAIL),
        store.path(workspace_id, orphan, Variant.PREVIEW),
        leftover,
        forgotten,
    }
    # What rows name, the import waiting for its start and the fresh upload stay.
    assert len(list(store.root.glob(f"*/{UUID(photo['id']).hex}.*"))) == 3
    assert archives.path(workspace_id, UUID(preview["id"])).exists()
    assert store.path(workspace_id, in_flight, Variant.ORIGINAL).exists()
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}/documents"))["items"]

    lost.write_bytes(PDF)  # restored from the backup
    status, report = await _check(api_database, store.root)
    assert status == 0, report
    assert report.count("in agreement") == 2


async def test_old_import_archives_go_when_no_import_is_unfinished(api_database, storage) -> None:
    """The usual state: every import is done, so no row names an archive. That
    is no sign of a wrong database while the photos are all named."""

    store, archives = storage
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    status, _photo = await alice.upload(f"/api/things/{lamp['id']}/photos", image_bytes(), "a.png")
    assert status == 201
    [workspace_dir] = [path for path in store.root.iterdir() if not path.name.startswith(".")]
    kept = _tree(store.root)
    forgotten = archives.path(UUID(hex=workspace_dir.name), uuid4())
    forgotten.parent.mkdir(parents=True, exist_ok=True)
    forgotten.write_bytes(b"PK")
    for path in _tree(store.root):
        _age(path)

    status, report = await _check(api_database, store.root, "--delete")
    assert status == 0, report
    assert _tree(store.root) == kept
