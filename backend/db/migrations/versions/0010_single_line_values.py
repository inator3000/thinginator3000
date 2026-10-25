"""single_line_values: one-line values saved before they had to be one line

Revision ID: 0010_single_line_values
Revises: 0009_builtin_fields
Create Date: 2026-10-25 19:30:00.000000

Since this revision a Thing's name, manufacturer, model, serial number and
vendor, a tag, a class's name, description and field names and units, a text
field's value and a document's name are one line (backend-kit's
``single_line=True``): Enter, Tab or a control character in one answers 422.
A value saved before (through the API, or a Homebox import) could still hold
one, so its form would answer 422 on a field that looks clean. Every such
column is run once through ``_one_line``, as the Homebox import makes them one
line today (line breaks and tabs → one space, other control characters go,
then trimmed; a copy, so that this revision does what it did whatever the
import becomes). An optional value left blank becomes NULL (a text field's
value row goes: no row is how a Thing holds an empty value); a required one
(a name) becomes "Unnamed". A tag or a custom class whose new name matches
another of its workspace whatever the case, or a field matching another of
its class, gets " (2)", " (3)"…, as these names must differ: nothing merges. A value that is
already one line is not written, so a second run changes nothing. A changed
name gets its ``name_key`` again from ``db.models.name_key``, imported when
the upgrade runs: the key is what the running app sorts and matches by, so it
must be the app's own. Only counts per column are logged, never a value. The
downgrade changes nothing: the old values are gone.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import NamedTuple, Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010_single_line_values"
down_revision: Union[str, Sequence[str], None] = "0009_builtin_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LOGGER = logging.getLogger("alembic.runtime.migration")

UNNAMED = "Unnamed"


class _Table(NamedTuple):
    name: str
    key: tuple[str, ...]
    # The one-line columns; ``name`` (if listed) is required and keyed.
    columns: tuple[str, ...]
    # Rows whose names must differ whatever their case: the scope column, the
    # name's length, and which rows count (SQL).
    distinct_in: str | None = None
    max_length: int = 0
    distinct_where: str = "1 = 1"
    name_key: bool = False
    # A row that is only this value: no row is an empty value.
    delete_blank: bool = False


TABLES = (
    _Table(
        "things",
        ("id",),
        ("name", "manufacturer", "model", "serial_number", "vendor"),
        name_key=True,
    ),
    _Table("tags", ("id",), ("name",), "workspace_id", 64, name_key=True),
    _Table(
        "thing_classes",
        ("id",),
        ("name", "description"),
        "workspace_id",
        120,
        "builtin_key IS NULL",  # uq_thing_classes_workspace_name_key
        name_key=True,
    ),
    _Table("class_fields", ("id",), ("name", "unit"), "class_id", 80),
    _Table("thing_field_values", ("thing_id", "field_id"), ("text_value",), delete_blank=True),
    _Table("thing_files", ("id",), ("name",)),
)


# The Homebox import's ``_one_line`` as of this revision.
_BREAK_RUN = re.compile(r"\s*[\t\n\v\f\r\x85\u2028\u2029]\s*")


def _one_line(text: str) -> str:
    joined = _BREAK_RUN.sub(" ", text)
    return "".join(char for char in joined if unicodedata.category(char) != "Cc")


def _clean(column: str, value: str | None) -> str | None:
    if value is None or _one_line(value) == value:
        return value
    single = _one_line(value).strip()
    if column == "name":
        return single or UNNAMED
    return single or None


def _distinct(name: str, taken: set[str], max_length: int, name_key) -> str:
    """``name``, or the first of "name (2)", "name (3)"… no other row has."""

    candidate, number = name, 1
    while name_key(candidate) in taken:
        number += 1
        suffix = f" ({number})"
        candidate = name[: max_length - len(suffix)].rstrip() + suffix
    taken.add(name_key(candidate))
    return candidate


def _upgrade_table(bind, table: _Table, name_key) -> None:
    scope = (table.distinct_in,) if table.distinct_in else ()
    read = (*table.key, *scope, *table.columns)
    rows = bind.execute(
        sa.text(f"SELECT {', '.join(read)}, {table.distinct_where} AS counts FROM {table.name}")
    ).all()
    changed = dict.fromkeys(table.columns, 0)
    updates = []
    for row in rows:
        values = dict(zip(read, row[: len(read)], strict=True))
        update = {}
        for column in table.columns:
            single = _clean(column, values[column])
            if single != values[column]:
                update[column] = single
                changed[column] += 1
        updates.append((values, update, bool(row[-1])))

    renamed = 0
    if table.distinct_in:
        # Names that stay as they are hold their keys; a changed one takes a free one.
        taken: dict[object, set[str]] = {}
        for values, update, counts in updates:
            if counts and "name" not in update:
                taken.setdefault(values[table.distinct_in], set()).add(name_key(values["name"]))
        for values, update, counts in sorted(updates, key=lambda item: str(item[0]["id"])):
            if counts and "name" in update:
                scope_taken = taken.setdefault(values[table.distinct_in], set())
                name = _distinct(update["name"], scope_taken, table.max_length, name_key)
                renamed += name != update["name"]
                update["name"] = name

    for values, update, _counts in updates:
        if not update:
            continue
        where = " AND ".join(f"{column} = :key_{column}" for column in table.key)
        keys = {f"key_{column}": values[column] for column in table.key}
        if table.delete_blank and all(value is None for value in update.values()):
            bind.execute(sa.text(f"DELETE FROM {table.name} WHERE {where}"), keys)
            continue
        if table.name_key and "name" in update:
            update["name_key"] = name_key(update["name"])
        assignments = ", ".join(f"{column} = :{column}" for column in update)
        bind.execute(
            sa.text(f"UPDATE {table.name} SET {assignments} WHERE {where}"), {**update, **keys}
        )
    for column, count in changed.items():
        if count:
            LOGGER.info("%s.%s: %d value(s) made one line", table.name, column, count)
    if renamed:
        LOGGER.info("%s.name: %d name(s) numbered to stay distinct", table.name, renamed)


def upgrade() -> None:
    """Upgrade schema."""
    from db.models import name_key

    bind = op.get_bind()
    for table in TABLES:
        _upgrade_table(bind, table, name_key)


def downgrade() -> None:
    """Downgrade schema: nothing (the values before cannot come back, nor need to)."""
