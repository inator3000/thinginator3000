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

from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.thing_query import sections
from app.application.thing_query.catalog import (
    Catalog,
    ClassRef,
    FieldRef,
    load_catalog,
    ref_key,
    stored_currencies,
)
from app.application.thing_query.compiler import KEYS, compile_query
from app.application.thing_query.sorting import SORT_KEYS, SortTerm, names_fields, sort_terms
from app.application.thing_query.syntax import (
    MAX_DEPTH,
    MAX_LENGTH,
    MAX_TERMS,
    All,
    Any,
    Condition,
    Node,
    Not,
    QueryError,
    Span,
    Text,
    parse,
    walk,
)


def names_classes(node: Node | None) -> bool:
    """Whether resolving ``node`` needs the workspace's classes."""

    if node is None:
        return False
    return names_fields(node) or any(
        isinstance(item, Condition) and (len(item.key) == 2 or item.key[0].casefold() == "class")
        for item in walk(node)
    )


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

    def condition(self) -> ColumnElement[bool]:
        """The query as a condition on ``Thing`` within its workspace."""

        return compile_query(self.node, self.catalog, self.workspace_id)

    def sorts(self) -> list[SortTerm]:
        """Its ``sort:`` terms, in order."""

        return sort_terms(self.node, self.catalog)


async def read(db: AsyncSession, workspace_id: UUID, text: str) -> Query:
    """``text`` parsed, with the catalog loaded only if it names a class."""

    node = parse(text)
    catalog = await load_catalog(db, workspace_id) if names_classes(node) else Catalog()
    if names_currencies(node):
        catalog = replace(catalog, currencies=await stored_currencies(db, workspace_id))
    return Query(node, catalog, workspace_id)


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


def referenced_fields(node: Node | None, catalog: Catalog) -> list[tuple[ClassRef, FieldRef]]:
    out: list[tuple[ClassRef, FieldRef]] = []
    if node is None:
        return out
    for item in walk(node):
        if not isinstance(item, Condition) or len(item.key) != 2:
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
    "Node",
    "Not",
    "Query",
    "QueryError",
    "SortTerm",
    "Span",
    "Text",
    "compile_query",
    "condition",
    "find_path",
    "load_catalog",
    "names_classes",
    "parse",
    "read",
    "ref_key",
    "referenced_fields",
    "sort_terms",
    "walk",
]
