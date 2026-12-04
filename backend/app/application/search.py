"""The global search's providers (backend kit ``inator_backend_kit.search``).

Things go through ``queries.list_things``, the query behind
``GET /things``: the same language (``class:server ram>=64``), the same
workspace filter, the same order, and what is typed laid over the
workspace's default search as the Things page lays it (a typed term about a
key takes the place of the default's terms about it). When neither the text
nor the default lets the Things of a status through (wanted, gone), they
come last in a group of their own per status: Wanted, then Gone. Lists and
classes are few per workspace and matched by name here. Nothing is stored.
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
from app.application.thing_query import Catalog, load_catalog
from app.application.thing_query.compiler import keys_of, term_key
from app.application.thing_query.syntax import (
    All,
    Any,
    Condition,
    Node,
    Not,
    QueryError,
    Text,
    parse,
)
from app.application.things import queries as thing_queries
from app.contracts.things import SortDirection, ThingSort
from db.models import DEFAULT_SEARCH, THING_STATUSES, Workspace

# How many Things are read to pick the best few by title: the query sorts by
# name, the dialog wants the closest names first.
_CANDIDATES = 40
_PLAIN = "Read as plain text"


def _quoted(text: str) -> str:
    """The whole text as one quoted phrase: the language reads it as plain
    words, whatever it holds (``5"``, ``a:b``)."""

    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _keys_about(text: str, catalog: Catalog) -> set[str]:
    """The keys the terms of ``text`` are about, however deep and under
    whichever name (``maker`` is ``details.manufacturer``); none for a text
    the language can't read (it is searched as plain words)."""

    try:
        node = parse(text)
    except QueryError:
        return set()
    return keys_of(node, catalog) if node is not None else set()


def _words(node: Node) -> list[str]:
    """The free words of ``node``, not those left out with ``-``."""

    if isinstance(node, Text):
        return [node.value]
    if isinstance(node, (All, Any)):
        return [word for item in node.items for word in _words(item)]
    return []


def plain_words(text: str) -> str:
    """What a name is matched by: the text's free words (``class:server nas``
    is ``nas``), as the Things page's ``queryWords``; a text the language
    can't read is all words."""

    try:
        node = parse(text)
    except QueryError:
        return text.strip()
    return " ".join(_words(node)) if node is not None else ""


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


def _default_kept(base: str, typed: str, catalog: Catalog) -> list[str]:
    """The default search's terms that ``typed`` leaves in place."""

    said = _keys_about(typed, catalog)
    return [term for term in _side_by_side(base) if not (_keys_about(term, catalog) & said)]


def with_default_search(base: str, typed: str, catalog: Catalog) -> str:
    """What the Things page sends for ``typed`` over the default search
    ``base`` (``withDefaultSearch``): ``status:wanted`` in place of
    ``status:owned``, ``status:any`` drops it;
    the default's other terms stay, first."""

    return " ".join(part for part in (*_default_kept(base, typed, catalog), typed.strip()) if part)


def _names_status(node: Condition, status: str, catalog: Catalog) -> bool | None:
    """For a status term with values: whether ``status`` is among them
    (``status:owned|wanted``). None for any other term (another key,
    ``status:any``, ``status:*``)."""

    if term_key(node, catalog) != "status" or node.op not in (":", "=") or node.value is None:
        return None
    return status in {value.strip().casefold() for value in node.value.split("|")}


def _leaves_out(node: Node, status: str, catalog: Catalog) -> bool:
    """Whether a term is sure to find no Thing of ``status`` (gone):
    ``status:owned``, ``-status:gone``, an OR of such, an AND holding one.
    A term about anything else may find them."""

    if isinstance(node, Condition):
        return _names_status(node, status, catalog) is False
    if isinstance(node, Not):
        return (
            isinstance(node.item, Condition) and _names_status(node.item, status, catalog) is True
        )
    if isinstance(node, Any):
        return all(_leaves_out(item, status, catalog) for item in node.items)
    if isinstance(node, All):
        return any(_leaves_out(item, status, catalog) for item in node.items)
    return False


def _hides(status: str, base: str, typed: str, catalog: Catalog) -> bool:
    """Whether ``typed`` over ``base`` leaves the Things of ``status`` out:
    it names no status, and a status term of the default does."""

    if "status" in _keys_about(typed, catalog):
        return False
    for term in _default_kept(base, typed, catalog):
        if "status" not in _keys_about(term, catalog):
            continue
        try:
            node = parse(term)
        except QueryError:
            continue
        if node is not None and _leaves_out(node, status, catalog):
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
    """Things, the Things that hold Things, or the Things of one status the
    default search leaves out (``status``: Wanted, Gone). ``holds`` keeps to
    the Things that hold something (True) or hold nothing (False). ``also``
    is laid over the text as if typed after it (``has:children``,
    ``status:gone``); ``unless_said`` too, while the text says nothing about
    its key (a status group's ``is:any``: a default's ``is:`` term let go of,
    unless the text has an ``is:`` of its own)."""

    roles = None

    def __init__(
        self,
        *,
        key: str,
        label: str,
        holds: bool | None,
        icon: str,
        also: str = "",
        unless_said: str = "",
        status: str | None = None,
    ) -> None:
        self.key = key
        self.label = label
        self._holds = holds
        self._icon = icon
        self._also = also
        self._unless_said = unless_said
        self._status = status

    async def _page(self, q: str, context: OperationContext, db: AsyncSession) -> dict:
        return await thing_queries.list_things(
            q=q,
            parent_id=None,
            top_level=False,
            within=None,
            holds=self._holds,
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
        self, base: str, text: str, catalog: Catalog, context: OperationContext, db: AsyncSession
    ) -> tuple[dict, str, str, str | None]:
        """The page for ``text`` over ``base``: as typed, else as plain text;
        a default the workspace can no longer search by (a class it names was
        renamed) gives way to the built-in one, as on the Things page."""

        also = self._also
        if self._unless_said and not (
            _keys_about(self._unless_said, catalog) & _keys_about(text, catalog)
        ):
            also = " ".join(part for part in (also, self._unless_said) if part)
        last: InvalidInputError | None = None
        for default in dict.fromkeys((base, DEFAULT_SEARCH)):
            for words, notice in ((text, None), (_quoted(text), _PLAIN)):
                typed = " ".join(part for part in (words, also) if part)
                try:
                    page = await self._page(
                        with_default_search(default, typed, catalog), context, db
                    )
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
        catalog = await load_catalog(db, context.workspace_id)
        if self._status and "status" in _keys_about(request.text, catalog):
            # The text asks for a status of its own: no group of their own.
            return None
        base = await _default_search(context, db)
        if self._status and not any(
            _hides(self._status, default, request.text, catalog)
            for default in dict.fromkeys((base, DEFAULT_SEARCH))
        ):
            # Neither the workspace's default nor the built-in one (its
            # fallback) leaves these out: no group, and nothing to read.
            return None
        page, used, typed, notice = await self._found(base, request.text, catalog, context, db)
        if self._status and not _hides(self._status, used, request.text, catalog):
            # The default search (the one used) lets these Things through:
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
        if self._status:
            # A Thing the default search leaves out never leads as the top hit.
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
                "Quantity": item.get("quantity") if item.get("quantity", 1) != 1 else None,
                "Inside": item.get("children_count") or None,
            },
        )


class ListsProvider:
    key = "lists"
    label = "Lists"
    roles = None

    async def search(
        self, request: SearchRequest, *, context: OperationContext, db: AsyncSession
    ) -> SearchResult | None:
        # The Things language's terms are not about lists: their words are.
        words = plain_words(request.text)
        if not words:
            return None
        found = (await list_commands.list_lists(workspace=context, db=db)).items
        scored = [(title_score(words, one.name), one) for one in found]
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
    ) -> SearchResult | None:
        words = plain_words(request.text)
        if not words:
            return None
        found = (await class_queries.list_classes(workspace=context, db=db))["items"]
        scored = [(title_score(words, one["name"]), one) for one in found]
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
        # A Thing shows once: in Things, or in Has things inside when it holds any.
        _ThingsLike(key="things", label="Things", holds=False, icon="inventory"),
        _ThingsLike(
            key="places",
            label="Has things inside",
            holds=None,
            icon="storage",
            also="has:children",
        ),
        ListsProvider(),
        ClassesProvider(),
        # Last, one group per status the default search leaves out (the
        # built-in one: Wanted, then Gone), while the text names no status.
        *(
            _ThingsLike(
                key=status,
                label=status.capitalize(),
                holds=None,
                icon="inventory",
                also=f"status:{status}",
                unless_said="is:any",
                status=status,
            )
            for status in THING_STATUSES
        ),
    ]
)
