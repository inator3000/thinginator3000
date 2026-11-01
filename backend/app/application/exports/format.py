"""Thinginator's own export: a ZIP of ``manifest.json``, ``things.json`` and ``files/``.

``manifest.json`` says what the archive is. ``things.json`` holds the classes
used, the workspace's built-in classes and the Things, parents before their
children, each naming the others by ids that mean something in this export
only (``t1``, ``c1``, ``f1``): no row id, workspace, user, email or token ever
leaves. ``files/`` holds each photo's and document's bytes as uploaded, under
a number; thumbnails are made again by whoever imports them.
"""

from __future__ import annotations

FORMAT = "thinginator-export"
VERSION = 1
MANIFEST_ENTRY = "manifest.json"
THINGS_ENTRY = "things.json"
FILES_PREFIX = "files/"

_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/avif": ".avif",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
}


def file_entry(number: int, content_type: str) -> str:
    """Where the export's ``number``-th file sits, named by what its bytes proved to be."""

    return f"{FILES_PREFIX}{number}{_EXTENSIONS.get(content_type, '')}"
