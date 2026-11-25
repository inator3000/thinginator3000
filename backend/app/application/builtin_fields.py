"""The built-in classes' own fields, Details and Purchase & warranty: one spec.

Each field is a column of the Thing (``app.application.things.builtin``). What
the rest of the application knows about one is declared here and read from
here: its name on the page, its type, the key the search, ``sort:`` and the
table name it by, the other names the search reads as that key (its
aliases), whether a workspace may hide it, and where it stands in its block
by default. The search's sections (``thing_query.sections``), the sort
(``thing_query.sorting``), the CSV table, the API's docs and the frontend
(``frontend/src/api/generated/builtin-fields.json``, written by
``scripts/export_builtin_fields.py``) all read this spec instead of lists of
their own.

The order of ``fields`` is the block's default order, the one a workspace sees
until it moves a field (``thing_classes.field_order``): Quantity first in
Details. ``span`` 2 is a field that takes both columns of the block's
two-column grid (the price with its currency: Price | Currency); every other
field takes one, so Purchase & warranty reads ``Bought on | Warranty until``,
``Shop | Link``, ``Price | Currency``, and one column on a phone in the same
order.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BuiltinField:
    # The Thing's column.
    column: str
    # Its name on the page.
    name: str
    # ``text``, ``number``, ``url``, ``date`` or ``money`` (a price with its currency).
    type: str
    # How the search (``maker:``), ``sort:`` and the table name it.
    key: str
    # Other names the search reads as ``key`` (``manufacturer:`` is ``maker:``).
    aliases: tuple[str, ...] = ()
    # Whether ``sort:<key>`` orders by it.
    sortable: bool = True
    # Quantity and price (with its currency) drive totals and counts: a
    # workspace cannot hide them.
    hideable: bool = True
    # Columns of the block's two-column grid it takes.
    span: int = 1


@dataclass(frozen=True)
class BuiltinBlockSpec:
    key: str
    name: str
    # In the block's default order.
    fields: tuple[BuiltinField, ...]

    def field(self, column: str) -> BuiltinField | None:
        return next((item for item in self.fields if item.column == column), None)


DETAILS = BuiltinBlockSpec(
    key="details",
    name="Details",
    fields=(
        BuiltinField("quantity", "Quantity", "number", "quantity", ("qty",), hideable=False),
        BuiltinField("manufacturer", "Manufacturer", "text", "maker", ("manufacturer",)),
        BuiltinField("model", "Model", "text", "model"),
        BuiltinField("serial_number", "Serial number", "text", "serial", ("serial_number",)),
    ),
)
PURCHASE = BuiltinBlockSpec(
    key="purchase",
    name="Purchase & warranty",
    fields=(
        BuiltinField("purchased_at", "Bought on", "date", "bought"),
        BuiltinField("warranty_until", "Warranty until", "date", "warranty"),
        BuiltinField("vendor", "Shop", "text", "shop", ("vendor",)),
        BuiltinField("link", "Link", "url", "link", sortable=False),
        BuiltinField("price", "Price", "money", "price", hideable=False, span=2),
    ),
)
BLOCK_SPECS: tuple[BuiltinBlockSpec, ...] = (DETAILS, PURCHASE)
BLOCK_SPEC = {block.key: block for block in BLOCK_SPECS}


def order_of(block: BuiltinBlockSpec, custom: list[str], stored: list | None) -> list[str]:
    """The block's fields in a workspace's order (``thing_classes.field_order``,
    ``stored``): its columns by name and its custom fields by id (``custom``,
    in their own order). A column the stored order leaves out stands at its
    default place, a custom field it leaves out at the end; with nothing
    stored, the spec's order, then the custom fields."""

    columns = [item.column for item in block.fields]
    known = set(columns) | set(custom)
    order = [entry for entry in dict.fromkeys(stored or []) if entry in known]
    for index, column in enumerate(columns):
        if column not in order:
            order.insert(min(index, len(order)), column)
    return order + [entry for entry in custom if entry not in order]


def every_field() -> list[BuiltinField]:
    return [item for block in BLOCK_SPECS for item in block.fields]


def field_by_key(key: str) -> BuiltinField | None:
    """The built-in field the search names ``key`` or one of its aliases (any case)."""

    folded = key.casefold()
    return next(
        (item for item in every_field() if folded == item.key or folded in item.aliases), None
    )


def alias_keys() -> dict[str, str]:
    """Each alias with the key it stands for: ``{"manufacturer": "maker", "qty": "quantity"…}``."""

    return {alias: item.key for item in every_field() for alias in item.aliases}


def search_names_text() -> str:
    """``maker`` (or ``manufacturer``), ``model``…: the keys and their aliases, for the API's docs."""

    parts = []
    for item in every_field():
        names = " or ".join(f"``{alias}``" for alias in item.aliases)
        parts.append(f"``{item.key}``" + (f" (or {names})" if names else ""))
    return ", ".join(parts)


def spec_document() -> dict:
    """The spec as data: what ``scripts/export_builtin_fields.py`` writes for the frontend."""

    return {
        "blocks": [
            {
                "key": block.key,
                "name": block.name,
                "fields": [
                    {
                        "column": item.column,
                        "name": item.name,
                        "type": item.type,
                        "key": item.key,
                        "aliases": list(item.aliases),
                        "sortable": item.sortable,
                        "hideable": item.hideable,
                        "span": item.span,
                    }
                    for item in block.fields
                ],
            }
            for block in BLOCK_SPECS
        ]
    }
