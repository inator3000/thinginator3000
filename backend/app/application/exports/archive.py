"""The export's ZIP, written as it is sent.

``zipfile`` writes into a sink that nothing can seek in, so each entry ends
with a data descriptor and the only bytes held at a time are the chunk on its
way out. Reads and writes happen in worker threads; the consumer's pace sets
how fast the next chunk is read from disk. A failure while files are being
read ends the response without a central directory: a broken download, never
a ZIP that looks complete. A file gone from the store since the snapshot
(deleted meanwhile) is left out and named in ``missing.json``, the last entry.
"""

from __future__ import annotations

import contextlib
import json
import logging
import zipfile
from collections.abc import AsyncGenerator

import anyio

from app.application.exports import format as export_format
from app.application.exports.snapshot import ExportedFile, ExportSnapshot
from app.ports.files import FileStore, Variant

LOGGER = logging.getLogger(__name__)
CHUNK_BYTES = 256 * 1024


class _Sink:
    """What ``zipfile`` wrote since the last ``drain``. Without ``tell`` or
    ``seek``, so ``zipfile`` treats it as a stream."""

    def __init__(self) -> None:
        self._pending: list[bytes] = []

    def write(self, data) -> int:
        self._pending.append(bytes(data))
        return len(data)

    def flush(self) -> None:
        pass

    def drain(self) -> bytes:
        data = b"".join(self._pending)
        self._pending.clear()
        return data


def _info(name: str, snapshot: ExportSnapshot, compression: int, size: int) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, snapshot.exported_at.timetuple()[:6])
    info.compress_type = compression
    # Only a hint here: whether the entry needs ZIP64 fields.
    info.file_size = size
    return info


def _write_json(archive: zipfile.ZipFile, name: str, snapshot: ExportSnapshot, data: bytes) -> None:
    with archive.open(_info(name, snapshot, zipfile.ZIP_DEFLATED, len(data)), "w") as out:
        out.write(data)


async def archive_chunks(snapshot: ExportSnapshot, store: FileStore) -> AsyncGenerator[bytes]:
    sink = _Sink()
    archive = zipfile.ZipFile(sink, "w")
    try:
        await anyio.to_thread.run_sync(
            _write_json, archive, export_format.MANIFEST_ENTRY, snapshot, snapshot.manifest
        )
        await anyio.to_thread.run_sync(
            _write_json, archive, export_format.THINGS_ENTRY, snapshot, snapshot.things
        )
        if snapshot.lists is not None:
            await anyio.to_thread.run_sync(
                _write_json, archive, export_format.LISTS_ENTRY, snapshot, snapshot.lists
            )
        # Compressed and on its way: no need to hold it while files are read.
        snapshot.things = b""
        snapshot.lists = None
        yield sink.drain()
        missing: list[str] = []
        for item in snapshot.files:
            # Closed here too when the client goes away while a file is read.
            async with contextlib.aclosing(
                _file_chunks(archive, sink, snapshot, item, store, missing)
            ) as chunks:
                async for chunk in chunks:
                    yield chunk
        if missing:
            # Listed in ``things.json`` and not in the ZIP: the archive says so.
            await anyio.to_thread.run_sync(
                _write_json,
                archive,
                export_format.MISSING_ENTRY,
                snapshot,
                json.dumps({"files": missing}, indent=2).encode(),
            )
        await anyio.to_thread.run_sync(archive.close)
        yield sink.drain()
    finally:
        # Given up part way: what ``zipfile`` would still write goes nowhere.
        with contextlib.suppress(ValueError, OSError):
            archive.close()


async def _file_chunks(
    archive: zipfile.ZipFile,
    sink: _Sink,
    snapshot: ExportSnapshot,
    item: ExportedFile,
    store: FileStore,
    missing: list[str],
) -> AsyncGenerator[bytes]:
    stored = await anyio.to_thread.run_sync(
        store.open, snapshot.workspace_id, item.id, Variant.ORIGINAL
    )
    if stored is None:
        # Removed since the snapshot.
        LOGGER.warning("An exported file is gone from the store file_id=%s", item.id)
        missing.append(item.entry)
        return
    with stored:
        info = _info(item.entry, snapshot, zipfile.ZIP_STORED, stored.size)
        out = await anyio.to_thread.run_sync(archive.open, info, "w")

        def next_chunk() -> bool:
            data = stored.handle.read(CHUNK_BYTES)
            out.write(data)
            return bool(data)

        try:
            while await anyio.to_thread.run_sync(next_chunk):
                yield sink.drain()
        finally:
            out.close()
    yield sink.drain()
