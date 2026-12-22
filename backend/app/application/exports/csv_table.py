"""Things as a CSV table: the Things table's columns, for a spreadsheet.

UTF-8 with a byte order mark, so Excel reads Cyrillic names as they are;
RFC 4180 quoting with CRLF line ends; a cell a spreadsheet would run as a
formula (``=``, ``+``, ``-``, ``@``) starts with an apostrophe instead. Each
row carries its label number, place, status, quantity, price, what it cost
in all (its purchases: ``things.value``) and in what currency, purchase date
and warranty end whether the table shows them or not; the table's other
columns (class, maker, a class field…) as it shows them. Rows come a page at a time, so a table of any size is sent as read.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from decimal import Decimal

from app.application import thing_query
from app.application.builtin_fields import every_field
from app.application.errors import columns_invalid
from app.application.things import columns as field_columns
from app.application.things import value
from app.contracts.lists import DEFAULT_COLUMNS
from app.contracts.things import ThingStatus

BOM = "﻿"
# At most this many table columns, as the table itself shows.
MAX_COLUMNS = 40
# ASCII, so a place reads the same in any spreadsheet and any encoding it
# guesses; the app itself shows "›".
PATH_SEPARATOR = " / "

STATUS_LABELS = {
    ThingStatus.OWNED.value: "Owned",
    ThingStatus.WANTED.value: "Wanted",
    ThingStatus.GONE.value: "Gone",
}

# The table's built-in columns by their key, each with the headers it is
# written as (Price is three: what one cost, what all of it did, and in what).
_BUILTIN_HEADERS: dict[str, tuple[str, ...]] = {
    "name": ("Name",),
    "class": ("Class",),
    "place": ("Place",),
    "status": ("Status",),
    "quantity": ("Quantity",),
    "maker": ("Maker",),
    "model": ("Model",),
    "serial": ("Serial number",),
    "price": ("Price", "Total", "Currency"),
    "bought": ("Purchase date",),
    "warranty": ("Warranty until",),
    "added": ("Added",),
    "changed": ("Changed",),
}
# Every row has these, after the columns asked for, unless the workspace
# hides the built-in field one shows (and it was not asked for).
_ALWAYS = ("place", "status", "quantity", "price", "bought", "warranty")
_HIDDEN_WITH = {item.key: item.column for item in every_field()}

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
# A plain number is no formula: a negative one stays a number.
_PLAIN_NUMBER = re.compile(r"-?\d+(\.\d+)?")


def guarded(text: str) -> str:
    """``text`` as a cell no spreadsheet runs: one that starts as a formula
    would gets a leading apostrophe."""

    if text.startswith(_FORMULA_START) and not _PLAIN_NUMBER.fullmatch(text):
        return "'" + text
    return text


@dataclass(frozen=True)
class Column:
    key: str
    header: str
    unit: str | None = None
    # A class field's type: a yes/no's cell says Yes or No.
    field_type: str | None = None


@dataclass(frozen=True)
class Table:
    columns: tuple[Column, ...]

    @property
    def field_paths(self) -> list[str]:
        """The class fields the list must carry values of."""

        return list(
            dict.fromkeys(c.key for c in self.columns if field_columns.is_column_path(c.key))
        )


def checked_columns(keys: list[str] | None) -> list[str]:
    """The table's columns as asked (``name``, ``server.ram``), each once,
    Name always; the table's default without any."""

    asked = list(dict.fromkeys(keys or DEFAULT_COLUMNS))
    if len(asked) > MAX_COLUMNS or not all(
        key in _BUILTIN_HEADERS or field_columns.is_column_path(key) for key in asked
    ):
        raise columns_invalid(MAX_COLUMNS)
    return asked if "name" in asked else ["name", *asked]


def table(
    keys: list[str] | None, catalog: thing_query.Catalog, hidden_fields: Iterable[str]
) -> Table:
    """The CSV's columns: its label number, those asked in their order, then
    each one every row has that was not asked for."""

    asked = checked_columns(keys)
    hidden = set(hidden_fields)
    always = [
        key for key in _ALWAYS if key not in asked and _HIDDEN_WITH.get(key, key) not in hidden
    ]
    out = [Column("label", "Label number")]
    for key in [*asked, *always]:
        if key in _BUILTIN_HEADERS:
            out.extend(
                Column(f"{key}:{i}", header) for i, header in enumerate(_BUILTIN_HEADERS[key])
            )
            continue
        total = thing_query.total_of_path(catalog, key)
        if total is not None:
            out.append(Column(key, total.label))
            continue
        found = thing_query.find_path(catalog, key)
        if found is None:
            out.append(Column(key, key))
            continue
        cls, item = found
        header = f"{cls.name} · {item.name}"
        out.append(
            Column(key, f"{header} ({item.unit})" if item.unit else header, item.unit, item.type)
        )
    return Table(tuple(out))


def _money(amount: Decimal | None) -> str:
    return "" if amount is None else format(amount, "f")


def _date(day) -> str:
    return "" if day is None else day.isoformat()


YES_NO = {"true": "Yes", "false": "No"}


def _cell(thing: dict, column: Column) -> str:
    key = column.key
    if key == "label":
        return thing["asset_label"] or ""
    if field_columns.is_column_path(key):
        text = thing["fields"].get(key)
        if text is None:
            return ""
        if column.field_type == "boolean":
            # As the Thing shows it; a date is its day already, a choice its option.
            return YES_NO.get(text, text)
        return text
    builtin, _, part = key.partition(":")
    match builtin:
        case "name":
            return thing["name"]
        case "class":
            return ", ".join(cls["name"] for cls in thing["classes"])
        case "place":
            return PATH_SEPARATOR.join(step["name"] for step in thing["path"])
        case "status":
            return STATUS_LABELS.get(thing["status"], thing["status"])
        case "quantity":
            return str(thing["quantity"])
        case "maker":
            return thing["manufacturer"] or ""
        case "model":
            return thing["model"] or ""
        case "serial":
            return thing["serial_number"] or ""
        case "price":
            if part == "0":
                return _money(thing["price"])
            # The row's currency is its price's; bought in another too, that
            # part is in the totals alone.
            costs = thing["costs"]
            if thing["price"] is not None:
                currency = thing["currency"] or ""
            else:
                currency = next(iter(costs), "")
            return _money(costs.get(currency)) if part == "1" else currency
        case "bought":
            return _date(thing["purchased_at"])
        case "warranty":
            return _date(thing["warranty_until"])
        case "added":
            return _date(thing["created_at"].date())
        case "changed":
            return _date(thing["updated_at"].date())
    return ""


def _lines(rows: Iterable[list[str]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerows([guarded(cell) for cell in row] for row in rows)
    return out.getvalue()


class _Totals:
    """What the owned Things cost together in each currency, as the value of
    what a place holds counts it (``things.value``), never converted."""

    def __init__(self) -> None:
        self._by_currency: dict[str, tuple[Decimal, int]] = {}

    def add(self, thing: dict) -> None:
        if thing["status"] != ThingStatus.OWNED.value:
            return
        for currency, cost in thing["costs"].items():
            total, things = self._by_currency.get(currency, (Decimal(0), 0))
            self._by_currency[currency] = (total + cost, things + 1)

    def rows(self, table: Table, first_currency: str | None) -> list[list[str]]:
        lines = value.currency_lines(
            [(c, total, things) for c, (total, things) in self._by_currency.items()],
            first_currency,
        )
        out = []
        for line in lines:
            row = []
            for column in table.columns:
                if column.key == "name:0":
                    row.append(f"Total owned ({line['things']})")
                elif column.key == "price:1":
                    row.append(_money(line["total"]))
                elif column.key == "price:2":
                    row.append(line["currency"])
                else:
                    row.append("")
            out.append(row)
        return out


async def csv_chunks(
    table: Table,
    pages: AsyncIterator[list[dict]],
    *,
    totals: bool = False,
    first_currency: str | None = None,
) -> AsyncIterator[bytes]:
    """The CSV, a chunk per page of Things (list items with ``fields``): its
    header first, with ``totals`` a row per currency of what the owned ones
    cost last."""

    yield (BOM + _lines([[column.header for column in table.columns]])).encode()
    sums = _Totals()
    async for things in pages:
        if totals:
            for thing in things:
                sums.add(thing)
        if things:
            yield _lines(
                [_cell(thing, column) for column in table.columns] for thing in things
            ).encode()
    if totals:
        rows = sums.rows(table, first_currency)
        if rows:
            yield _lines(rows).encode()
