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


MANUFACTURER = Column("manufacturer", "text", "manufacturer", "maker")
MODEL = Column("model", "text", "model", "model")
SERIAL = Column("serial_number", "text", "serial_number", "serial")
QUANTITY = Column("quantity", "number", "quantity", "quantity", every=True)
BOUGHT = Column("purchased_at", "date", "bought", "bought")
PRICE = Column("price", "number", "price", "price")
CURRENCY = Column("currency", "currency", "currency")
SHOP = Column("vendor", "text", "shop", "shop")
LINK = Column("link", "text", "link")
WARRANTY = Column("warranty_until", "date", "warranty", "warranty")
# Top-level keys only: no section shows them.
ADDED = Column("created_at", "date", "added", "added", every=True, instant=True)
CHANGED = Column("updated_at", "date", "changed", "changed", every=True, instant=True)
NOTES = Column("notes", "text", "notes")

# By ``ref_key`` of the field's name on the page: no added field may take one.
SECTIONS: dict[str, dict[str, Column]] = {
    "details": {
        "manufacturer": MANUFACTURER,
        "model": MODEL,
        "serial_number": SERIAL,
        "quantity": QUANTITY,
    },
    "purchase": {
        "bought_on": BOUGHT,
        "price": PRICE,
        "currency": CURRENCY,
        "shop": SHOP,
        "link": LINK,
        "warranty_until": WARRANTY,
    },
}
# Their short names, the top-level keys': an added field of that name comes first.
SHORT_NAMES: dict[str, dict[str, Column]] = {
    "details": {"maker": MANUFACTURER, "serial": SERIAL},
    "purchase": {"bought": BOUGHT, "vendor": SHOP, "warranty": WARRANTY},
}
SECTION_NAMES = {"details": "Details", "purchase": "Purchase & warranty"}


def reserved_section(name: str) -> str | None:
    """The built-in section a class name would shadow in the search (``Details``,
    ``PURCHASE``, ``details!``), as its page names it; ``None`` if it is free."""

    return SECTION_NAMES.get(ref_key(name))


# The keys of one part that are a built-in field.
TOP_LEVEL = {
    "maker": MANUFACTURER,
    "manufacturer": MANUFACTURER,
    "model": MODEL,
    "serial": SERIAL,
    "price": PRICE,
    "bought": BOUGHT,
    "warranty": WARRANTY,
    "shop": SHOP,
    "qty": QUANTITY,
    "quantity": QUANTITY,
    "added": ADDED,
    "changed": CHANGED,
    "link": LINK,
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
