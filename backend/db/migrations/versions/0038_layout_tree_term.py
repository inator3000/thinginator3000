"""Stored searches: ``layout:rows`` is written ``layout:tree``

Revision ID: 0038_layout_tree_term
Revises: 0037_encrypted_ntfy_tokens
Create Date: 2026-11-24 23:30:00

The ``layout:`` term named the Things page's first view ``rows`` for the one
release that had it; the page calls that view the tree, and from this
revision the term does too: ``layout:tree``. ``layout:rows`` no longer reads.
This revision rewrites the term in every search the database keeps, so none
saved meanwhile stops working:

- ``workspaces.default_search``
- ``lists.q`` (a dynamic list's search)
- ``dashboard_cards.query``, ``dashboard_tiles.query`` and
  ``dashboard_tiles.note_query``

Only the value of a ``layout:`` term is changed (``layout:rows``,
``LAYOUT:Rows``, ``layout:"rows"`` each become ``layout:tree``); the rest of
the search is left byte for byte, and text in quotes (``name:"layout:rows"``)
is no term and stays. A list's ``view`` stays ``rows``: that is the value the
tree is kept as. Running it again finds nothing more to change.

The downgrade writes ``layout:tree`` back as ``layout:rows`` for the release
before, which reads only that.
"""

import logging
import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0038_layout_tree_term"
down_revision: Union[str, Sequence[str], None] = "0037_encrypted_ntfy_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.runtime.migration")

# Every column that keeps a search, by table: (key column, search columns).
SEARCHES = {
    "workspaces": ("id", ("default_search",)),
    "lists": ("id", ("q",)),
    "dashboard_cards": ("id", ("query",)),
    "dashboard_tiles": ("id", ("query", "note_query")),
}

# As the query parser reads a word (``thing_query/syntax.py`` at this
# revision): it ends at a space, ``(``, ``)`` or ``"``; a key and ``:`` start
# a term, whose value is the rest of the word or a quoted text right after.
_STOP = frozenset('()"')
_LAYOUT = re.compile(r"layout:", re.IGNORECASE)


def _quoted_end(text: str, start: int) -> tuple[int, bool]:
    """Where the quoted text opened at ``start`` ends (past its closing
    quote, ``\\"`` and ``\\\\`` inside it), and whether it is closed: one never
    closed runs to the end of ``text``."""

    i = start + 1
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text) and text[i + 1] in '"\\':
            i += 2
            continue
        if text[i] == '"':
            return i + 1, True
        i += 1
    return len(text), False


def _unquote(raw: str) -> str:
    return re.sub(r'\\(["\\])', r"\1", raw[1:-1])


def rewrite(text: str, old: str, new: str) -> str:
    """``text`` with the value of each ``layout:`` term that reads as ``old``
    (any case, spaces at its ends aside, quoted or not) written ``new``."""

    out: list[str] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char.isspace() or char in "()-":
            out.append(char)
            i += 1
            continue
        if char == '"':
            end, _ = _quoted_end(text, i)
            out.append(text[i:end])
            i = end
            continue
        end = i
        while end < len(text) and not text[end].isspace() and text[end] not in _STOP:
            end += 1
        word = text[i:end]
        if not _LAYOUT.fullmatch(word, 0, 7):
            out.append(word)
            i = end
            continue
        if end > i + 7:
            value_start, value_end, value = i + 7, end, word[7:]
        elif end < len(text) and text[end] == '"':
            value_start = end
            value_end, closed = _quoted_end(text, end)
            value = _unquote(text[value_start:value_end]) if closed else ""
        else:
            out.append(word)
            i = end
            continue
        out.append(text[i : i + 7])
        out.append(new if value.strip().casefold() == old else text[value_start:value_end])
        i = value_end
    return "".join(out)


def _rewrite_all(old: str, new: str) -> None:
    bind = op.get_bind()
    for table, (key, columns) in SEARCHES.items():
        changed = 0
        for column in columns:
            rows = bind.execute(
                sa.text(f"SELECT {key}, {column} FROM {table} WHERE {column} ILIKE '%layout:%'")
            ).all()
            for row_id, text in rows:
                written = rewrite(text, old, new)
                if written != text:
                    bind.execute(
                        sa.text(f"UPDATE {table} SET {column} = :text WHERE {key} = :id"),
                        {"text": written, "id": row_id},
                    )
                    changed += 1
        log.info("layout:%s -> layout:%s: %d in %s", old, new, changed, table)


def upgrade() -> None:
    _rewrite_all("rows", "tree")


def downgrade() -> None:
    _rewrite_all("tree", "rows")
