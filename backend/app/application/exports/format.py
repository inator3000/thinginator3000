"""Thinginator's own export: a ZIP of ``manifest.json``, ``things.json``,
``lists.json`` and ``files/``.

``manifest.json`` says what the archive is. ``things.json`` holds the classes
used, the workspace's built-in classes and the Things, parents before their
children, each naming the others by ids that mean something in this export
only (``t1``, ``c1``, ``f1``): no row id, workspace, user, email or token ever
leaves. ``lists.json`` (version 2, the whole workspace's export only) holds its
lists, a static one's Things named by those ids. ``files/`` holds each photo's
and document's bytes as uploaded, under a number, without thumbnails.

A Thing's repeating maintenance (version 3) is its ``maintenance_series``,
each named by an id of that Thing only (``s1``) that its entries' ``series``
names; a skipped entry has its ``skipped_on``.
"""

from __future__ import annotations

FORMAT = "thinginator-export"
# 2: ``lists.json``. A version 1 export has no lists and imports as before.
# 3: maintenance series and skipped entries; an older one has neither.
VERSION = 3
LISTS_VERSION = 2
MAINTENANCE_SERIES_VERSION = 3
MANIFEST_ENTRY = "manifest.json"
THINGS_ENTRY = "things.json"
LISTS_ENTRY = "lists.json"
# The files ``things.json`` names that the archive does not hold, when there are any.
MISSING_ENTRY = "missing.json"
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
