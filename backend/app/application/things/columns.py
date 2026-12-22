"""The columns a table of Things shows beyond a summary's own: a class field's
value by its path (``server.ram``, as the query language names it), and the
sorts by a column.

A column sort orders by four keys: whether the Thing lacks the value (those
come last in both directions, as a Thing without a price does), the value
(a number as a number, text in any case), the name, the id. A path the
workspace has no field for, or a slot's, is a column every Thing lacks: the
list comes by name.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, case, func, literal, select
from sqlalchemy.orm import aliased

from app.application import thing_query
from app.application.classes.state import ThingClasses, number_text
from app.contracts.things import ThingSort
from db.models import Thing, ThingClass, ThingClassLink, ThingFieldValue

# ``class.field``: each part a query's name of it (letters, digits, ``_``, ``-``).
FIELD_PATH = re.compile(r"^[\w-]{1,200}\.[\w-]{1,200}$")
MAX_FIELDS = 40
# A number field's value, or a sum of them over many Things and their pieces, as
# a cursor carries it: text, read back as a Decimal. Past any sum the list gives.
MAX_NUMBER = Decimal("1e36")

COLUMN_SORTS = frozenset(
    {
        ThingSort.STATUS,
        ThingSort.QUANTITY,
        ThingSort.MAKER,
        ThingSort.MODEL,
        ThingSort.SERIAL,
        ThingSort.SHOP,
        ThingSort.ASSET,
        ThingSort.BOUGHT,
        ThingSort.CLASS,
        ThingSort.PLACE,
        ThingSort.FIELD,
    }
)
_TEXT_COLUMNS = {
    ThingSort.MAKER: Thing.manufacturer,
    ThingSort.MODEL: Thing.model,
    ThingSort.SERIAL: Thing.serial_number,
    ThingSort.SHOP: Thing.vendor,
}


def is_field_path(path: str) -> bool:
    return bool(FIELD_PATH.match(path))


def is_column_path(path: str) -> bool:
    """A class field's path, or a ``total(...)`` (``total(price)``)."""

    return is_field_path(path) or thing_query.is_total_path(path)


def field_values(
    catalog: thing_query.Catalog, paths: list[str], classes: ThingClasses
) -> dict[str, str | None]:
    """The Thing's value of each field ``paths`` names, as its page shows it
    (a number without its trailing zeros); ``None`` where it has none, its
    class is not applied, the field is a slot or the workspace has no such field."""

    # A field added to Details or Purchase has a value while the Thing shows the block.
    applied = {cls.id for cls in [*classes.classes, *classes.builtin]}
    out: dict[str, str | None] = {}
    for path in paths:
        found = thing_query.find_path(catalog, path)
        text = None
        if found is not None:
            cls, item = found
            if cls.id in applied and item.type != "item":
                value = classes.values.get(item.id)
                if value is not None:
                    if item.type == "number":
                        number = value.number_value
                        text = number_text(number) if number is not None else None
                    else:
                        text = value.text_value
        out[path] = text
    return out


def _blank(column: ColumnElement) -> ColumnElement[bool]:
    return func.trim(func.coalesce(column, "")) == ""


def _text(column: ColumnElement) -> tuple[ColumnElement[Any], ColumnElement[Any]]:
    return case((_blank(column), 1), else_=0), func.lower(func.coalesce(column, ""))


def sort_columns(
    sort: ThingSort, workspace_id: UUID, found: tuple[Any, Any] | None
) -> tuple[ColumnElement[int], ColumnElement[Any], type, bool]:
    """The ``(missing, value)`` keys of a column sort, the value's cursor
    type, and whether the value is a number carried as text."""

    if sort == ThingSort.STATUS:
        return literal(0), Thing.status, str, False
    if sort == ThingSort.QUANTITY:
        return literal(0), Thing.quantity, int, False
    if sort == ThingSort.ASSET:
        return (
            case((Thing.asset_id.is_(None), 1), else_=0),
            func.coalesce(Thing.asset_id, 0),
            int,
            False,
        )
    if sort in _TEXT_COLUMNS:
        return (*_text(_TEXT_COLUMNS[sort]), str, False)
    if sort == ThingSort.BOUGHT:
        return (
            case((Thing.purchased_at.is_(None), 1), else_=0),
            func.coalesce(Thing.purchased_at, date.min),
            date,
            False,
        )
    if sort == ThingSort.CLASS:
        # The first class applied, by name.
        first = (
            select(ThingClass.name_key)
            .join(
                ThingClassLink,
                (ThingClassLink.class_id == ThingClass.id)
                & (ThingClassLink.workspace_id == ThingClass.workspace_id),
            )
            .where(ThingClassLink.workspace_id == workspace_id, ThingClassLink.thing_id == Thing.id)
            .order_by(ThingClassLink.position)
            .limit(1)
            .scalar_subquery()
        )
        return case((first.is_(None), 1), else_=0), func.coalesce(first, ""), str, False
    if sort == ThingSort.PLACE:
        # The Thing it is directly in, by name; one inside nothing has none.
        parent = aliased(Thing)
        name = (
            select(parent.name_key)
            .where(parent.workspace_id == workspace_id, parent.id == Thing.parent_id)
            .scalar_subquery()
        )
        return case((name.is_(None), 1), else_=0), func.coalesce(name, ""), str, False
    assert sort == ThingSort.FIELD
    if found is None or found[1].type == "item":
        return literal(1), literal(""), str, False
    cls, item = found
    # A field added to a built-in class has a value while the Thing shows that block.
    has_class = cls.carried(workspace_id)
    column = ThingFieldValue.number_value if item.type == "number" else ThingFieldValue.text_value
    value = (
        select(column)
        .where(
            ThingFieldValue.workspace_id == workspace_id,
            ThingFieldValue.thing_id == Thing.id,
            ThingFieldValue.field_id == item.id,
        )
        .scalar_subquery()
    )
    if item.type == "number":
        missing = case((value.is_(None) | ~has_class, 1), else_=0)
        return missing, func.coalesce(value, 0), str, True
    missing = case((_blank(value) | ~has_class, 1), else_=0)
    if item.type == "choice" and item.options:
        # In the order of the field's list (one it no longer has after them).
        place = case(
            *((value == option, at) for at, option in enumerate(item.options)),
            else_=len(item.options),
        )
        return missing, place, int, False
    # A date's ``2026-11-29`` sorts as text in date order, a yes/no's ``false`` before ``true``.
    return missing, func.lower(func.coalesce(value, "")), str, False


def number_from_cursor(text: object) -> Decimal | None:
    """A number field's cursor value read back; ``None`` if it is not one this list gave."""

    if not isinstance(text, str):
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and abs(value) < MAX_NUMBER else None


def number_for_cursor(value: object) -> str:
    return format(Decimal(str(value)), "f")
