"""``sort:`` terms: how a query orders the Things it finds.

``sort:price`` sorts from the smallest, ``sort:price:desc`` from the largest
(``:asc`` says the first). A key is one of ``SORT_KEYS`` or a class field
as the query names it (``server.ram``), a built-in field the same way
(``purchase.price`` is ``price``, ``details.<added field>`` a class field's). Several ``sort:`` terms break ties in
the order they are written; ``sort:any`` lets go of those before it, as
``key:any`` does of any key. A ``sort:`` term finds nothing: it stands on
its own at the top of the query, not in ``( )`` (the parser refuses that),
beside ``OR`` or after ``-``.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.builtin_fields import alias_keys
from app.application.thing_query.catalog import Catalog, ClassRef, FieldRef
from app.application.thing_query.sections import resolve
from app.application.thing_query.syntax import (
    SORT_PLACE,
    TOTAL,
    All,
    Condition,
    Node,
    QueryError,
    Span,
    summed_name,
    walk,
)
from app.application.thing_query.totals import Total, resolve_total

# What ``sort:`` sorts by besides class fields: the Sort menu's, then the table's columns.
SORT_KEYS = (
    "name",
    "added",
    "changed",
    "bought",
    "price",
    "warranty",
    "status",
    "quantity",
    "maker",
    "model",
    "serial",
    "shop",
    "asset",
    "class",
    "place",
)
# Each built-in field's aliases (``builtin_fields``): ``sort:manufacturer`` is ``sort:maker``.
_ALIASES = alias_keys()
DIRECTIONS = ("asc", "desc")


@dataclass(frozen=True)
class SortTerm:
    """One ``sort:`` term: a key of ``SORT_KEYS``, a class field (``found``)
    or what a Thing and everything inside it add up to (``total``)."""

    key: str | None
    found: tuple[ClassRef, FieldRef] | None
    descending: bool
    span: Span
    total: Total | None = None


def is_sort(node: Node) -> bool:
    return isinstance(node, Condition) and len(node.key) == 1 and node.key[0].casefold() == "sort"


def _fail(message: str, span: Span) -> QueryError:
    return QueryError(message, span.start, span.end)


def _top_items(node: Node) -> tuple[Node, ...]:
    return node.items if isinstance(node, All) else (node,)


def names_fields(node: Node | None) -> bool:
    """Whether a ``sort:`` term of ``node`` names a class field."""

    return node is not None and any(
        is_sort(item) and "." in (item.value or "") for item in _top_items(node)
    )


def _resolve(node: Condition, catalog: Catalog) -> SortTerm:
    assert node.value is not None and node.value_span is not None
    span = node.value_span
    quoted = span.end - span.start != len(node.value)
    key, colon, direction = node.value.rpartition(":")
    if not colon or direction.casefold() not in DIRECTIONS:
        key, direction = node.value, "asc"
    # Where the key stands, for a message about it alone.
    key_span = span if quoted else Span(span.start, span.start + len(key))
    summed = TOTAL.fullmatch(key)
    if summed is not None:
        # ``sort:sum(server.ram)``: the field inside the parentheses.
        at = key_span.start + summed.start(1) if not quoted else key_span.start
        parts = summed.group(1).split(".")
        spans, start = [], at
        for part in parts:
            spans.append(Span(start, start + len(part)))
            start += len(part) + 1
        total = resolve_total(catalog, tuple(parts), tuple(spans), summed_name(summed))
        return SortTerm(None, None, direction.casefold() == "desc", node.span, total)
    if "." in key:
        class_name, _, field_name = key.partition(".")
        resolved = resolve(catalog, class_name, field_name, key_span, key_span)
        if resolved.column is not None:
            if resolved.column.sort is None:
                raise _fail(f"There is no sort by {key}: sort by {', '.join(SORT_KEYS)}", key_span)
            return SortTerm(resolved.column.sort, None, direction.casefold() == "desc", node.span)
        assert resolved.found is not None
        found, item = resolved.found
        if item.type == "item":
            raise _fail(
                f"{found.name}.{item.name} is a slot: sort by a field with a value", key_span
            )
        return SortTerm(None, (found, item), direction.casefold() == "desc", node.span)
    name = _ALIASES.get(key.casefold(), key.casefold())
    if name not in SORT_KEYS:
        raise _fail(
            f'There is no sort "{key}". Sort by {", ".join(SORT_KEYS)} or a class field '
            "(class.field), with :desc for the largest first",
            key_span,
        )
    return SortTerm(name, None, direction.casefold() == "desc", node.span)


def sort_terms(node: Node | None, catalog: Catalog) -> list[SortTerm]:
    """The ``sort:`` terms of ``node`` in order, each resolved in ``catalog``;
    ``[]`` when the query names no sort (or lets go of it with ``sort:any``).
    Raises ``QueryError`` for one out of place or naming no sort."""

    if node is None:
        return []
    top = _top_items(node)
    for item in walk(node):
        if is_sort(item) and not any(item is one for one in top):
            raise _fail(SORT_PLACE, item.span)  # type: ignore[union-attr]
    out: list[SortTerm] = []
    for item in top:
        if not is_sort(item):
            continue
        assert isinstance(item, Condition)
        if item.op == "any":
            out = []
            continue
        if item.op != ":" or item.value is None:
            raise _fail("sort takes :, as in sort:price or sort:price:desc", item.span)
        out.append(_resolve(item, catalog))
    return out


__all__ = ["DIRECTIONS", "SORT_KEYS", "SortTerm", "is_sort", "names_fields", "sort_terms"]
