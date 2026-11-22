"""The global search's providers (backend kit ``inator_backend_kit.search``).

Things and places go through ``queries.list_things``, the query behind
``GET /things``: the same language (``class:server ram>=64``), the same
workspace filter, the same order. Lists and classes are few per workspace
and matched by name here. Nothing is stored.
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
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.classes import queries as class_queries
from app.application.lists import commands as list_commands
from app.application.things import queries as thing_queries
from app.contracts.things import SortDirection, ThingSort, ThingStatus

# How many Things are read to pick the best few by title: the query sorts by
# name, the dialog wants the closest names first.
_CANDIDATES = 40
_PLAIN = "Read as plain text"


def _quoted(text: str) -> str:
    """The whole text as one quoted phrase: the language reads it as plain
    words, whatever it holds (``5"``, ``a:b``)."""

    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _mentions_status(text: str) -> bool:
    return "status:" in text.casefold() or "status=" in text.casefold()


def _things_url(q: str) -> str:
    return "/things?" + urlencode({"q": q}, quote_via=quote)


class _ThingsLike:
    roles = None

    def __init__(self, *, key: str, label: str, is_place: bool, icon: str) -> None:
        self.key = key
        self.label = label
        self._is_place = is_place
        self._icon = icon

    async def _page(self, q: str, context: OperationContext, db: AsyncSession) -> dict:
        return await thing_queries.list_things(
            q=q,
            parent_id=None,
            top_level=False,
            within=None,
            is_place=self._is_place,
            # Gone Things only when the text asks for a status, as the Things
            # page's default search hides them.
            status=None if _mentions_status(q) else [ThingStatus.OWNED, ThingStatus.WANTED],
            tag=None,
            sort=ThingSort.NAME,
            direction=SortDirection.ASC,
            limit=_CANDIDATES,
            cursor=None,
            workspace=context,
            db=db,
        )

    async def search(
        self, request: SearchRequest, *, context: OperationContext, db: AsyncSession
    ) -> SearchResult:
        q = request.text
        notice = None
        try:
            page = await self._page(q, context, db)
        except InvalidInputError as error:
            if error.code != errors.QUERY_INVALID:
                raise
            q = _quoted(request.text)
            notice = _PLAIN
            page = await self._page(q, context, db)
        hits = [self._hit(item, request.text) for item in page["items"]]
        # Stable: equal scores keep the query's name order.
        hits.sort(key=lambda hit: -hit.score)
        more = q if not self._is_place else f"{q} is:place"
        return SearchResult(
            hits=hits[: request.limit],
            total=page["total"],
            more_url=_things_url(more),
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
        _ThingsLike(key="places", label="Places", is_place=True, icon="storage"),
        ListsProvider(),
        ClassesProvider(),
    ]
)
