"""Thinginator's own export: a ZIP of ``manifest.json``, ``things.json``,
``lists.json`` and ``files/``.

``manifest.json`` says what the archive is. ``things.json`` holds the classes
(the whole workspace's export: every one; a part's: those used), the
workspace's built-in classes and the Things, parents before their
children, each naming the others by ids that mean something in this export
only (``t1``, ``c1``, ``f1``): no row id, workspace, user, email or token ever
leaves. ``lists.json`` (version 2, the whole workspace's export only) holds its
lists, a static one's Things named by those ids, and its maintenance rules
(``maintenance_rules``: a name and a search each, and ``"muted": true`` on a
muted rule only; an older import leaves them out). ``files/`` holds each photo's
and document's bytes as uploaded, under a number, without thumbnails.

A Thing's repeating maintenance (version 3) is its ``maintenance_series``,
each named by an id of that Thing only (``s1``) that its entries' ``series``
names; a skipped entry has its ``skipped_on``.

``things.json``'s ``tags`` (version 4) are the workspace's (a part's: those its
Things carry and every tag above one), parents first, each by its name with the tag it sits under
(``parent``, by name), its ``icon`` and ``color`` when it has them.

``default_classes`` (version 5, the whole workspace's export only) are the
classes a new Thing gets, in order. A class's field (version 5) has its ``default`` and what it ``follows``: a field
of the export (``{"field": "f3"}``) or one of a Thing's own columns
(``{"column": "price"}``). A Thing's ``unfollowed`` are the fields changed by
hand there, which follow no more. Of its ``purchases`` the one its own purchase
fields read as is ``shown``; a ``receipt`` names one of its documents' ``file``.
A Thing's ``updated_at`` and a file's ``added_at`` are when it was changed and
added there.
"""

from __future__ import annotations

FORMAT = "thinginator-export"
# 2: ``lists.json``. A version 1 export has no lists and imports as before.
# 3: maintenance series and skipped entries; an older one has neither.
# 4: ``things.json``'s ``tags``: where each tag sits, its icon and colour; an
#    older one has none, and its tags come in at the top as before.
# 5: what a field follows, its default, and what else a workspace needs to
#    behave the same after a move; an older one says nothing of them.
VERSION = 5
LISTS_VERSION = 2
MAINTENANCE_SERIES_VERSION = 3
DEFAULTS_VERSION = 5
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

    # A text's stored type names its encoding too: ``text/plain; charset=utf-8``.
    media_type = content_type.partition(";")[0].strip()
    return f"{FILES_PREFIX}{number}{_EXTENSIONS.get(media_type, '')}"
