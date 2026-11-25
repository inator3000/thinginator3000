"""The built-in classes, Details and Purchase & warranty, as a query names them.

Their own fields are columns of the Thing (``app.application.things.builtin``):
``details.manufacturer`` reads ``Thing.manufacturer``, ``purchase.price``
``Thing.price``. The fields a workspace adds to them are class fields of its
``thing_classes`` row of the block (``Catalog.sections``):
``details.<field>`` reads their values like any class field's.

``details`` and ``purchase`` are reserved: no class of a workspace's own
may go by a name the search reads as one of them (``reserved_section``), so
``details.*`` and ``purchase.*`` always name the sections.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.builtin_fields import BLOCK_SPECS, BuiltinField
from app.application.thing_query.catalog import Catalog, ClassRef, FieldRef, ref_key
from app.application.thing_query.syntax import NameNotFound, QueryError, Span


@dataclass(frozen=True)
class Column:
    """A built-in field: a column of the Thing."""

    column: str
    # ``text``, ``number``, ``date`` or ``currency`` (a code compared whole).
    type: str
    # What a term about it is about (``compiler.term_key``): ``maker:`` and
    # ``details.manufacturer:`` are one key.
    key: str
    # Its ``sort:`` key, if it has one.
    sort: str | None = None
    # Every Thing has a value: ``:*`` and ``!`` find nothing new.
    every: bool = False
    # A date read off an instant (``created_at``): its UTC calendar day.
    instant: bool = False


def _column(item: BuiltinField) -> Column:
    return Column(
        item.column,
        # The search compares a price as a number and a link as text.
        {"money": "number", "url": "text"}.get(item.type, item.type),
        item.key,
        item.key if item.sortable else None,
        every=item.column == "quantity",
    )


# The built-in fields as the spec declares them (``builtin_fields``), by column.
_COLUMNS = {item.column: _column(item) for block in BLOCK_SPECS for item in block.fields}
QUANTITY = _COLUMNS["quantity"]
BOUGHT = _COLUMNS["purchased_at"]
PRICE = _COLUMNS["price"]
WARRANTY = _COLUMNS["warranty_until"]
# The currency belongs to the price: no field of its own in the spec.
CURRENCY = Column("currency", "currency", "currency")
# Top-level keys only: no section shows them.
ADDED = Column("created_at", "date", "added", "added", every=True, instant=True)
CHANGED = Column("updated_at", "date", "changed", "changed", every=True, instant=True)
NOTES = Column("notes", "text", "notes")

# By ``ref_key`` of the field's name on the page: no added field may take one.
SECTIONS: dict[str, dict[str, Column]] = {
    block.key: {
        **{ref_key(item.name): _COLUMNS[item.column] for item in block.fields},
        **({"currency": CURRENCY} if block.field("price") else {}),
    }
    for block in BLOCK_SPECS
}
# Their other names, the key and the aliases each declares: an added field of
# that name comes first.
SHORT_NAMES: dict[str, dict[str, Column]] = {
    block.key: {
        name: _COLUMNS[item.column]
        for item in block.fields
        for name in (item.key, *item.aliases)
        if name != ref_key(item.name)
    }
    for block in BLOCK_SPECS
}
SECTION_NAMES = {block.key: block.name for block in BLOCK_SPECS}


def reserved_section(name: str) -> str | None:
    """The built-in section a class name would shadow in the search (``Details``,
    ``PURCHASE``, ``details!``), as its page names it; ``None`` if it is free."""

    return SECTION_NAMES.get(ref_key(name))


# The keys of one part that are a built-in field: each one's key and aliases.
TOP_LEVEL = {
    **{
        name: _COLUMNS[item.column]
        for block in BLOCK_SPECS
        for item in block.fields
        for name in (item.key, *item.aliases)
    },
    "added": ADDED,
    "changed": CHANGED,
    "currency": CURRENCY,
    "notes": NOTES,
}


@dataclass(frozen=True)
class Resolved:
    """What ``class.field`` names: a built-in column, or a class field (of a
    class, or added to a section)."""

    column: Column | None = None
    found: tuple[ClassRef, FieldRef] | None = None


def _fail(message: str, span: Span) -> QueryError:
    return QueryError(message, span.start, span.end)


def _missing(message: str, span: Span) -> NameNotFound:
    return NameNotFound(message, span.start, span.end)


def column_key(catalog: Catalog, class_name: str, field_name: str) -> str | None:
    """The key of the built-in column ``class_name.field_name`` names in
    ``catalog``; ``None`` where it names a class field (or nothing)."""

    try:
        resolved = resolve(catalog, class_name, field_name, Span(0, 0), Span(0, 0))
    except QueryError:
        return None
    return resolved.column.key if resolved.column else None


def resolve(
    catalog: Catalog, class_name: str, field_name: str, class_span: Span, field_span: Span
) -> Resolved:
    """``class_name.field_name`` in ``catalog``. Raises ``QueryError`` where
    the workspace has no such class or field."""

    section = ref_key(class_name)
    if section in SECTIONS:
        column = SECTIONS[section].get(ref_key(field_name))
        if column is not None:
            return Resolved(column=column)
        added = catalog.sections.get(section)
        item = added.find_field(field_name) if added else None
        if added is not None and item is not None:
            return Resolved(found=(added, item))
        column = SHORT_NAMES[section].get(ref_key(field_name))
        if column is not None:
            return Resolved(column=column)
        raise _missing(f'{SECTION_NAMES[section]} has no field "{field_name}"', field_span)
    found = catalog.find(class_name)
    item = found.find_field(field_name) if found else None
    if found is not None and item is not None:
        return Resolved(found=(found, item))
    if found is not None:
        raise _missing(f'{found.name} has no field "{field_name}"', field_span)
    raise _missing(f'There is no class "{class_name}"', class_span)


__all__ = [
    "SECTIONS",
    "SECTION_NAMES",
    "SHORT_NAMES",
    "TOP_LEVEL",
    "Column",
    "Resolved",
    "column_key",
    "reserved_section",
    "resolve",
]
