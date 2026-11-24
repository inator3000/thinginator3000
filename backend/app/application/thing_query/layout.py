"""``layout:`` terms: how a list shows the Things a query finds.

``layout:tree``, ``layout:cards`` or ``layout:table``, as the Things page's
switcher names its views (a list without a tree, a Thing's Inside or a list's
own page, shows the tree's Things as rows); the last one written counts, ``layout:any`` lets go of those before it, as ``key:any`` does of any
key. Like ``sort:`` it finds every Thing and stands on its own at the top of
the query: not in ``( )`` (the parser refuses that), beside ``OR`` or after
``-``. The server only checks it: the page that lists the Things shows them so.
"""

from __future__ import annotations

from app.application.thing_query.syntax import (
    All,
    Condition,
    Node,
    QueryError,
    placed_alone,
    walk,
)

LAYOUTS = ("tree", "cards", "table")


def is_layout(node: Node) -> bool:
    return isinstance(node, Condition) and len(node.key) == 1 and node.key[0].casefold() == "layout"


def layout_of(node: Node | None) -> str | None:
    """The layout ``node`` asks for (``tree``, ``cards``, ``table``), ``None``
    for none (or one let go of with ``layout:any``). Raises ``QueryError`` for
    one out of place or naming no layout."""

    if node is None:
        return None
    top = node.items if isinstance(node, All) else (node,)
    for item in walk(node):
        if is_layout(item) and not any(item is one for one in top):
            raise QueryError(placed_alone("layout"), item.span.start, item.span.end)  # type: ignore[union-attr]
    out: str | None = None
    for item in top:
        if not is_layout(item):
            continue
        assert isinstance(item, Condition)
        if item.op == "any":
            out = None
            continue
        if item.op != ":" or item.value is None:
            raise QueryError("layout takes :, as in layout:table", item.span.start, item.span.end)
        value = item.value.strip().casefold()
        if value not in LAYOUTS:
            span = item.value_span or item.span
            raise QueryError(
                f'layout: takes {", ".join(LAYOUTS[:-1])} or {LAYOUTS[-1]}, not "{item.value}"',
                span.start,
                span.end,
            )
        out = value
    return out


__all__ = ["LAYOUTS", "is_layout", "layout_of"]
