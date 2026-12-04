"""Things: no place flag

Revision ID: 0067_drop_is_place
Revises: 0066_recently_added_eight
Create Date: 2026-12-04 16:00:00

A room, a shelf or a box is a Thing like any other: any Thing can hold
Things, and ``things.is_place`` goes. Every Thing keeps its parent, so every
path and every child stays where it was.

The search language loses ``is:place``. Every search the database keeps
(``workspaces.default_search``, ``lists.q``, ``maintenance_rules.q``,
``dashboard_cards.query``, ``dashboard_tiles.query`` and ``note_query``) is
rewritten where that is plain: a search of terms side by side (no quotes,
parentheses, ``OR`` or ``NOT``) loses its ``-is:place`` and has
``has:children`` for its ``is:place``. So the built-in ones read as before
(``status:owned -is:place`` is ``status:owned``, the Places tile's
``is:place !place`` is ``has:children !place``). Any other search that names
``is:place`` is left as it is, logged by table and id: it no longer reads
until someone edits it.

An import's counts (``thing_imports.preview`` and ``result``) name no
places: its places are among its things.

The downgrade brings the column back, every Thing with something inside it
a place, and the built-in searches as they were. A search this revision
rewrote otherwise is not told apart from one written later and stays.
"""

import json
import logging
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0067_drop_is_place"
down_revision: str | Sequence[str] | None = "0066_recently_added_eight"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.runtime.migration")

# Every column that keeps a search, by table: (key column, search columns).
SEARCHES = {
    "workspaces": ("id", ("default_search",)),
    "lists": ("id", ("q",)),
    "maintenance_rules": ("id", ("q",)),
    "dashboard_cards": ("id", ("query",)),
    "dashboard_tiles": ("id", ("query", "note_query")),
}

# The built-in searches as this revision writes them, and as they were: the
# downgrade puts these back (``dashboard/cards.py``, ``dashboard/home.py``).
BUILT_IN = {
    "": "-is:place",
    "added>-7d": "-is:place added>-7d",
    "has:children": "is:place",
    "has:children !place": "is:place !place",
    "status:wanted": "status:wanted -is:place",
    "status:gone": "status:gone -is:place",
    "sort:added:desc": "-is:place sort:added:desc",
    "has:children !place sort:name": "is:place !place sort:name",
}
# The Counts tiles a new dashboard had, by label: (query, note query).
TILES = {
    "Things": ("", "added>-7d"),
    "Places": ("has:children", "has:children !place"),
    "Wanted": ("status:wanted", None),
    "Gone": ("status:gone", None),
}

_IS_PLACE = re.compile(r"is:place", re.IGNORECASE)
_PLAIN = re.compile(r'["()]')
_WORDS = frozenset({"or", "not"})


def rewrite(text: str) -> str | None:
    """``text`` without ``is:place``: None when it has none, the same text
    when it is not plain enough to rewrite."""

    if not _IS_PLACE.search(text):
        return None
    words = text.split()
    if _PLAIN.search(text) or any(word.casefold() in _WORDS for word in words):
        return text
    out = []
    for word in words:
        folded = word.casefold()
        if folded == "-is:place":
            continue
        out.append("has:children" if folded == "is:place" else word)
    return " ".join(out)


def upgrade() -> None:
    bind = op.get_bind()
    left = 0
    for table, (key, columns) in SEARCHES.items():
        for column in columns:
            rows = bind.execute(
                sa.text(
                    f'SELECT {key}, "{column}" FROM {table} WHERE "{column}" ILIKE \'%is:place%\''
                )
            ).all()
            for row_id, text in rows:
                new = rewrite(text)
                if new is None:
                    continue
                if new == text:
                    left += 1
                    log.warning("%s.%s of %s still names is:place: %r", table, column, row_id, text)
                    continue
                bind.execute(
                    sa.text(f'UPDATE {table} SET "{column}" = :new WHERE {key} = :id'),
                    {"new": new, "id": row_id},
                )
    if left:
        log.warning("%d stored searches name is:place and were left as written", left)
    _fold_import_counts(bind)
    op.drop_column("things", "is_place")


def _folded(counts: object) -> object:
    """``counts`` with its ``places`` added to its ``things``."""

    if not isinstance(counts, dict) or "places" not in counts:
        return counts
    out = dict(counts)
    places = out.pop("places")
    if isinstance(places, int) and isinstance(out.get("things"), int):
        out["things"] += places
    return out


def _fold_import_counts(bind) -> None:
    for row_id, preview, result in bind.execute(
        sa.text("SELECT id, preview, result FROM thing_imports")
    ).all():
        preview = json.loads(preview) if isinstance(preview, str) else preview
        result = json.loads(result) if isinstance(result, str) else result
        new_preview = preview
        if isinstance(preview, dict) and isinstance(preview.get("counts"), dict):
            new_preview = {**preview, "counts": _folded(preview["counts"])}
        new_result = _folded(result)
        if new_preview == preview and new_result == result:
            continue
        bind.execute(
            sa.text(
                "UPDATE thing_imports SET preview = :preview, result = :result WHERE id = :id"
            ).bindparams(
                sa.bindparam("preview", type_=sa.JSON), sa.bindparam("result", type_=sa.JSON)
            ),
            {"preview": new_preview, "result": new_result, "id": row_id},
        )


def downgrade() -> None:
    op.add_column(
        "things",
        sa.Column("is_place", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "UPDATE things SET is_place = true WHERE EXISTS (SELECT 1 FROM things AS child"
            " WHERE child.workspace_id = things.workspace_id AND child.parent_id = things.id)"
        )
    )
    bind.execute(
        sa.text(
            "UPDATE workspaces SET default_search = 'status:owned -is:place'"
            " WHERE default_search = 'status:owned'"
        )
    )
    for label, (query, note_query) in TILES.items():
        bind.execute(
            sa.text(
                "UPDATE dashboard_tiles SET query = :old, note_query = :old_note"
                " WHERE label = :label AND query = :query"
                " AND note_query IS NOT DISTINCT FROM :note"
            ),
            {
                "label": label,
                "query": query,
                "note": note_query,
                "old": BUILT_IN[query],
                "old_note": BUILT_IN[note_query] if note_query is not None else None,
            },
        )
    for title, query in (
        ("Recently added", "sort:added:desc"),
        ("Places", "has:children !place sort:name"),
    ):
        bind.execute(
            sa.text(
                "UPDATE dashboard_cards SET query = :old"
                " WHERE kind = 'query' AND title = :title AND query = :query"
            ),
            {"title": title, "query": query, "old": BUILT_IN[query]},
        )
