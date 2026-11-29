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
    parse,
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


def tree_for_rows(text: str) -> str:
    """``text`` with each ``layout:rows`` written ``layout:tree``: the word the
    term took before it was named as the switcher names the view. Migration
    0038 rewrote the stored ones; an export made before it brings them in
    again. As it was when it cannot be read."""

    try:
        node = parse(text)
    except QueryError:
        return text
    spans = (
        [
            item.value_span
            for item in walk(node)
            if is_layout(item)
            and isinstance(item, Condition)
            and item.op == ":"
            and item.value is not None
            and item.value.strip().casefold() == "rows"
            and item.value_span is not None
        ]
        if node is not None
        else []
    )
    for span in sorted(spans, key=lambda one: one.start, reverse=True):
        text = f"{text[: span.start]}tree{text[span.end :]}"
    return text


def without_layout(text: str) -> str:
    """``text`` without its top-level ``layout:`` terms (``layout:any`` too):
    what it finds and in what order, which a page cursor is bound to, so a
    cursor of one layout goes on in another. Only the space beside a term cut
    out is read again (one between what is left), so two queries that differ
    in anything else still differ here. As it was when it cannot be read."""

    try:
        node = parse(text)
    except QueryError:
        return text
    if node is None:
        return text
    top = node.items if isinstance(node, All) else (node,)
    spans = [item.span for item in top if is_layout(item)]
    if not spans:
        return text
    pieces: list[str] = []
    at = 0
    for span in sorted(spans, key=lambda one: one.start):
        pieces.append(text[at : span.start])
        at = span.end
    pieces.append(text[at:])
    return " ".join(piece.strip() for piece in pieces if piece.strip())


__all__ = ["LAYOUTS", "is_layout", "layout_of", "tree_for_rows", "without_layout"]
