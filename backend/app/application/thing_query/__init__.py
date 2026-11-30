"""The Things search language, read on the server so that every list of
Things (the search box, and later a table view, saved views and dashboard
cards) means the same by the same query.

Use it in three steps, or ``read`` for the first two and ``condition`` for
all three::

    node = parse(text)                         # syntax; QueryError with a span
    catalog = await load_catalog(db, ws_id)    # the workspace's class names
    where = compile_query(node, catalog, ws_id)  # a SQL condition on Thing

A request that needs both the condition and the ``sort:`` terms reads the
query once (``read``) and asks the ``Query`` for each.

``referenced_fields`` lists the class fields a query names, in order (the
columns a table view of its results would show first).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from uuid import UUID

from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.thing_query import sections
from app.application.thing_query.catalog import (
    Catalog,
    ClassRef,
    FieldRef,
    ListRef,
    load_catalog,
    load_lists,
    ref_key,
    stored_currencies,
)
from app.application.thing_query.compiler import KEYS, compile_query
from app.application.thing_query.layout import layout_of, without_layout
from app.application.thing_query.sorting import SORT_KEYS, SortTerm, names_fields, sort_terms
from app.application.thing_query.syntax import (
    MAX_DEPTH,
    MAX_LENGTH,
    MAX_TERMS,
    All,
    Any,
    Condition,
    NameNotFound,
    Node,
    Not,
    QueryError,
    Span,
    Text,
    field_named,
    parse,
    walk,
)
from app.application.thing_query.today import search_today
from app.application.thing_query.totals import (
    Total,
    Totals,
    column_values,
    is_total_path,
    sort_keys,
    total_of_path,
)
from db.models import name_key


def names_classes(node: Node | None) -> bool:
    """Whether resolving ``node`` needs the workspace's classes."""

    if node is None:
        return False
    return names_fields(node) or any(
        isinstance(item, Condition)
        and (len(item.key) == 2 or item.key[0].casefold() == "class" or _names_a_field(item))
        for item in walk(node)
    )


def _names_a_field(item: Condition) -> bool:
    """``quantity<consumable.keep``: its value is a class's field."""

    named = field_named(item)
    return named is not None and len(named.key) == 2


def names_currencies(node: Node | None) -> bool:
    """Whether a term compares a price or a currency, which may name a code."""

    if node is None:
        return False
    return any(
        isinstance(item, Condition)
        and item.value is not None
        and item.key[-1].casefold() in ("price", "currency")
        for item in walk(node)
    )


@dataclass(frozen=True)
class Query:
    """A query read once: its syntax and, where it names classes or their
    fields, the workspace's catalog."""

    node: Node | None  # None: a query with no terms (only spaces)
    catalog: Catalog
    workspace_id: UUID
    # What ``today`` (and ``-7d`` on a date) counts from (``today.py``).
    today: date | None = None
    # The one walk of the tree its ``total(...)`` filters and sorts share.
    totals: Totals = field(init=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "totals", Totals(self.workspace_id))

    def condition(self) -> ColumnElement[bool]:
        """The query as a condition on ``Thing`` within its workspace."""

        return compile_query(
            self.node, self.catalog, self.workspace_id, self.totals, today=self.today
        )

    def sorts(self) -> list[SortTerm]:
        """Its ``sort:`` terms, in order."""

        return sort_terms(self.node, self.catalog)


def named_lists(node: Node | None) -> set[str]:
    """The names (``name_key``) of the lists ``list:`` terms of ``node`` name."""

    out: set[str] = set()
    if node is None:
        return out
    for item in walk(node):
        if (
            isinstance(item, Condition)
            and len(item.key) == 1
            and KEYS.get(item.key[0].casefold()) == "list"
            and item.value is not None
        ):
            # Each of ``a|b``, or the whole quoted value: a name never read is no harm.
            out.update(name_key(part) for part in (item.value, *item.value.split("|")))
    return out


async def read(
    db: AsyncSession, workspace_id: UUID, text: str, *, today: date | None = None
) -> Query:
    """``text`` parsed, with the catalog loaded only if it names a class, and
    the lists it names (``list:``) with their own searches. ``today``: the day
    its ``today`` is, else the request's account's (``today.search_today``)."""

    node = parse(text)
    lists = await load_lists(db, workspace_id, named_lists(node))
    nodes = [node, *(item.node for item in lists.values())]
    catalog = (
        await load_catalog(db, workspace_id)
        if any(names_classes(item) for item in nodes)
        else Catalog()
    )
    if any(names_currencies(item) for item in nodes):
        catalog = replace(catalog, currencies=await stored_currencies(db, workspace_id))
    if today is None:
        today = await search_today(db)
    return Query(node, replace(catalog, lists=lists), workspace_id, today)


async def condition(db: AsyncSession, workspace_id: UUID, text: str) -> ColumnElement[bool]:
    """``text`` as a condition on ``Thing`` within ``workspace_id``."""

    return (await read(db, workspace_id, text)).condition()


def find_path(catalog: Catalog, path: str) -> tuple[ClassRef, FieldRef] | None:
    """The class and field ``path`` names as a query does (``server.motherboard``,
    any case, a name's spaces as ``_``; ``details.firmware`` for a field added to
    a built-in class); ``None`` if the workspace has none, or the path is a
    built-in class's own field (``details.manufacturer``, a column of the Thing)."""

    class_name, dot, field_name = path.partition(".")
    if not dot:
        return None
    try:
        resolved = sections.resolve(catalog, class_name, field_name, Span(0, 0), Span(0, 0))
    except QueryError:
        return None
    return resolved.found


def builtin_sort(catalog: Catalog, path: str) -> str | None:
    """The ``sort:`` key of the built-in column ``path`` names
    (``details.manufacturer``: ``maker``), as ``sort:details.manufacturer``
    sorts; ``None`` where it names no built-in column or one there is no sort
    by (``purchase.link``)."""

    class_name, dot, field_name = path.partition(".")
    if not dot:
        return None
    try:
        resolved = sections.resolve(catalog, class_name, field_name, Span(0, 0), Span(0, 0))
    except QueryError:
        return None
    return resolved.column.sort if resolved.column is not None else None


def referenced_fields(node: Node | None, catalog: Catalog) -> list[tuple[ClassRef, FieldRef]]:
    out: list[tuple[ClassRef, FieldRef]] = []
    if node is None:
        return out
    for item in walk(node):
        if not isinstance(item, Condition) or len(item.key) != 2 or item.total:
            continue
        found = catalog.find(item.key[0])
        ref = found.find_field(item.key[1]) if found else None
        if found and ref and (found, ref) not in out:
            out.append((found, ref))
    return out


__all__ = [
    "KEYS",
    "MAX_DEPTH",
    "MAX_LENGTH",
    "MAX_TERMS",
    "SORT_KEYS",
    "All",
    "Any",
    "Catalog",
    "ClassRef",
    "Condition",
    "FieldRef",
    "ListRef",
    "NameNotFound",
    "Node",
    "Not",
    "Query",
    "QueryError",
    "SortTerm",
    "Span",
    "Text",
    "Total",
    "Totals",
    "builtin_sort",
    "column_values",
    "compile_query",
    "condition",
    "find_path",
    "is_total_path",
    "layout_of",
    "load_catalog",
    "load_lists",
    "named_lists",
    "names_classes",
    "parse",
    "read",
    "ref_key",
    "referenced_fields",
    "sort_keys",
    "sort_terms",
    "total_of_path",
    "walk",
    "without_layout",
]
