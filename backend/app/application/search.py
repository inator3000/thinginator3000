"""The global search's providers (backend kit ``inator_backend_kit.search``).

Things and places go through ``queries.list_things``, the query behind
``GET /things``: the same language (``class:server ram>=64``), the same
workspace filter, the same order, and what is typed laid over the
workspace's default search as the Things page lays it (a typed term about a
key takes the place of the default's terms about it). When neither the text
nor the default lets gone Things through, they come last in a group of
their own, Gone. Lists and classes are few per workspace and matched by name
here. Nothing is stored.
"""

from __future__ import annotations

from urllib.parse import quote, urlencode

from inator_backend_kit.context import OperationContext
from inator_backend_kit.errors import InvalidInputError
from inator_backend_kit.search import (
    SearchHit,
    SearchRegistry,
    SearchRequest,
    SearchResult,
    title_score,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.classes import queries as class_queries
from app.application.lists import commands as list_commands
from app.application.settings.commands import default_search
from app.application.thing_query.syntax import All, Any, Condition, Node, QueryError, parse, walk
from app.application.things import queries as thing_queries
from app.contracts.things import SortDirection, ThingSort
from db.models import DEFAULT_SEARCH, Workspace

# How many Things are read to pick the best few by title: the query sorts by
# name, the dialog wants the closest names first.
_CANDIDATES = 40
_PLAIN = "Read as plain text"


def _quoted(text: str) -> str:
    """The whole text as one quoted phrase: the language reads it as plain
    words, whatever it holds (``5"``, ``a:b``)."""

    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


# One key under two names, as the Things page reads them (``thingQuery.ts``).
_SAME_KEY = {"manufacturer": "maker", "qty": "quantity"}


def _keys_about(text: str) -> set[str]:
    """The keys the terms of ``text`` are about, however deep; none for a
    text the language can't read (it is searched as plain words)."""

    try:
        node = parse(text)
    except QueryError:
        return set()
    keys: set[str] = set()
    for item in walk(node) if node is not None else ():
        if isinstance(item, Condition):
            parts = [part.casefold() for part in item.key]
            keys.add(_SAME_KEY.get(parts[0], parts[0]) if len(parts) == 1 else ".".join(parts))
    return keys


def _side_by_side(text: str) -> list[str]:
    """The terms standing side by side at the top level of ``text``, each as
    written: a group is one, as is an OR and what it joins."""

    words: list[str] = []
    at = 0
    while at < len(text):
        if text[at].isspace():
            at += 1
            continue
        start, depth, quoted = at, 0, False
        while at < len(text):
            char = text[at]
            if quoted:
                if char == "\\":
                    at += 1
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char.isspace() and depth <= 0:
                break
            at += 1
        words.append(text[start:at])
    terms: list[str] = []
    joined = False
    for word in words:
        if joined or (word == "OR" and terms):
            terms[-1] += " " + word
            joined = word == "OR"
        else:
            terms.append(word)
    return terms


def _default_kept(base: str, typed: str) -> list[str]:
    """The default search's terms that ``typed`` leaves in place."""

    said = _keys_about(typed)
    return [term for term in _side_by_side(base) if not (_keys_about(term) & said)]


def with_default_search(base: str, typed: str) -> str:
    """What the Things page sends for ``typed`` over the default search
    ``base`` (``withDefaultSearch``): ``status:wanted`` in place of
    ``status:owned``, ``is:place`` of ``-is:place``, ``status:any`` drops it;
    the default's other terms stay, first."""

    return " ".join(part for part in (*_default_kept(base, typed), typed.strip()) if part)


def _leaves_gone_out(node: Node) -> bool:
    """Whether a status term is sure to find no gone Thing: ``status:owned``,
    an OR of such, an AND holding one."""

    if isinstance(node, Condition):
        return (
            node.op in (":", "=") and node.value is not None and "gone" not in node.value.casefold()
        )
    if isinstance(node, Any):
        return all(_leaves_gone_out(item) for item in node.items)
    if isinstance(node, All):
        return any(_leaves_gone_out(item) for item in node.items)
    return False


def _hides_gone(base: str, typed: str) -> bool:
    """Whether ``typed`` over ``base`` leaves gone Things out: it names no
    status, and a status term of the default does."""

    if "status" in _keys_about(typed):
        return False
    for term in _default_kept(base, typed):
        if "status" not in _keys_about(term):
            continue
        try:
            node = parse(term)
        except QueryError:
            continue
        if node is not None and _leaves_gone_out(node):
            return True
    return False


def _things_url(q: str) -> str:
    """The Things page searching ``q`` over its default search."""

    return "/things?" + urlencode({"default": "1", "q": q}, quote_via=quote)


async def _default_search(context: OperationContext, db: AsyncSession) -> str:
    row = (
        await db.execute(select(Workspace).where(Workspace.id == context.workspace_id))
    ).scalar_one()
    return default_search(row)


class _ThingsLike:
    """Things, places or gone Things. ``also`` is laid over the text as if
    typed after it (``is:place``, ``status:gone``)."""

    roles = None

    def __init__(
        self, *, key: str, label: str, is_place: bool | None, icon: str, also: str = ""
    ) -> None:
        self.key = key
        self.label = label
        self._is_place = is_place
        self._icon = icon
        self._also = also
        self._gone = also == "status:gone"

    async def _page(self, q: str, context: OperationContext, db: AsyncSession) -> dict:
        return await thing_queries.list_things(
            q=q,
            parent_id=None,
            top_level=False,
            within=None,
            is_place=self._is_place,
            status=None,
            tag=None,
            sort=ThingSort.NAME,
            direction=SortDirection.ASC,
            limit=_CANDIDATES,
            cursor=None,
            workspace=context,
            db=db,
        )

    async def _found(
        self, base: str, text: str, context: OperationContext, db: AsyncSession
    ) -> tuple[dict, str, str, str | None]:
        """The page for ``text`` over ``base``: as typed, else as plain text;
        a default the workspace can no longer search by (a class it names was
        renamed) gives way to the built-in one, as on the Things page."""

        last: InvalidInputError | None = None
        for default in dict.fromkeys((base, DEFAULT_SEARCH)):
            for words, notice in ((text, None), (_quoted(text), _PLAIN)):
                typed = " ".join(part for part in (words, self._also) if part)
                try:
                    page = await self._page(with_default_search(default, typed), context, db)
                except InvalidInputError as error:
                    if error.code != errors.QUERY_INVALID:
                        raise
                    last = error
                    continue
                return page, default, typed, notice
        assert last is not None
        raise last

    async def search(
        self, request: SearchRequest, *, context: OperationContext, db: AsyncSession
    ) -> SearchResult | None:
        if self._gone and "status" in _keys_about(request.text):
            # The text asks for a status of its own: no group of their own.
            return None
        base = await _default_search(context, db)
        page, used, typed, notice = await self._found(base, request.text, context, db)
        if self._gone and not _hides_gone(used, request.text):
            # The default search (the one used) lets gone Things through:
            # they are among the others already.
            return None
        hits = [self._hit(item, request.text) for item in page["items"]]
        # Stable: equal scores keep the query's name order.
        hits.sort(key=lambda hit: -hit.score)
        return SearchResult(
            hits=hits[: request.limit],
            total=page["total"],
            more_url=_things_url(typed),
            notice=notice,
        )

    def _hit(self, item: dict, text: str) -> SearchHit:
        path = " › ".join(step["name"] for step in item.get("path") or [])
        classes = ", ".join(one["name"] for one in item.get("classes") or [])
        subtitle = " · ".join(part for part in (path, classes) if part) or None
        name = item["name"]
        score = title_score(text, name)
        if score == 0.0:
            # Found by another field (a serial, a class field) or by keys.
            score = 0.2
        if self._gone:
            # A gone Thing never leads as the dialog's top hit.
            score *= 0.9
        return SearchHit(
            id=str(item["id"]),
            title=name,
            url=f"/things/{item['id']}",
            subtitle=subtitle,
            icon=self._icon,
            score=score,
            meta={
                "Status": str(item.get("status") or "") or None,
                "Asset": item.get("asset_label"),
                "Maker": item.get("manufacturer"),
                "Model": item.get("model"),
                "Quantity": item.get("quantity") if (item.get("quantity") or 1) != 1 else None,
                "Inside": item.get("children_count") or None,
            },
        )


class ListsProvider:
    key = "lists"
    label = "Lists"
    roles = None

    async def search(
        self, request: SearchRequest, *, context: OperationContext, db: AsyncSession
    ) -> SearchResult:
        found = (await list_commands.list_lists(workspace=context, db=db)).items
        scored = [(title_score(request.text, one.name), one) for one in found]
        matches = sorted(
            ((score, one) for score, one in scored if score > 0), key=lambda pair: -pair[0]
        )
        hits = [
            SearchHit(
                id=str(one.id),
                title=one.name,
                url=f"/lists/{one.id}" if one.kind == "static" else f"/things?list={one.id}",
                subtitle=(
                    f"{one.item_count} things"
                    if one.kind == "static"
                    else f"Search · {one.q}"
                    if one.q
                    else "Search"
                ),
                icon="lists",
                score=score,
                meta={"Kind": str(one.kind), "Shared": "yes" if one.shared else None},
            )
            for score, one in matches
        ]
        return SearchResult(hits=hits[: request.limit], total=len(hits), more_url="/lists")


class ClassesProvider:
    key = "classes"
    label = "Classes"
    roles = None

    async def search(
        self, request: SearchRequest, *, context: OperationContext, db: AsyncSession
    ) -> SearchResult:
        found = (await class_queries.list_classes(workspace=context, db=db))["items"]
        scored = [(title_score(request.text, one["name"]), one) for one in found]
        matches = sorted(
            ((score, one) for score, one in scored if score > 0), key=lambda pair: -pair[0]
        )
        hits = [
            SearchHit(
                id=str(one["id"]),
                title=one["name"],
                url=f"/classes/{one['id']}",
                subtitle=f"{len(one.get('fields') or [])} fields",
                icon="categories",
                score=score,
            )
            for score, one in matches
        ]
        return SearchResult(hits=hits[: request.limit], total=len(hits), more_url="/classes")


registry = SearchRegistry(
    [
        _ThingsLike(key="things", label="Things", is_place=False, icon="inventory"),
        _ThingsLike(key="places", label="Places", is_place=True, icon="storage", also="is:place"),
        ListsProvider(),
        ClassesProvider(),
        # Last: what the default search hides, when the text names no status.
        _ThingsLike(key="gone", label="Gone", is_place=None, icon="inventory", also="status:gone"),
    ]
)
