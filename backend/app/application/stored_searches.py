"""The searches a workspace keeps, when a name they use changes.

A maintenance rule, a dynamic list, a dashboard card or tile and the Things
page's default search hold their search as text, and a list or a card keeps the
columns and fields it shows as paths (``server.ram``). A class, a field or a
list renamed takes them along: each place that names it is written with its
new name, in the transaction that renames it.

What a search names is read as the search itself reads it (``thing_query``):
parsed, then resolved in the names as they were before the change. So
``class:SIM`` is not ``class:"SIM tray"``, ``"sim"`` in quotes alone is a text
and stays, and a search naming something else of the same spelling is left
alone. The new text is read again and must name the same things; one that
would not (too long, or a name the search cannot write) stays as it was, and
its page says what it no longer finds.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dashboard.cards import lock_dashboards
from app.application.thing_query import KEYS, load_catalog
from app.application.thing_query.catalog import Catalog, ref_key
from app.application.thing_query.sections import resolve
from app.application.thing_query.syntax import (
    TOTAL,
    Condition,
    QueryError,
    Span,
    field_named,
    parse,
    walk,
)
from db.models import (
    DashboardCard,
    DashboardTile,
    MaintenanceRule,
    ThingList,
    Workspace,
    name_key,
)

# A name written without quotes; any other is quoted.
_WORD = re.compile(r"[\w-]+")
_DIRECTIONS = ("asc", "desc")
_NOWHERE = Span(0, 0)


@dataclass(frozen=True)
class Names:
    """What a workspace's searches can name: its classes with their fields, and
    its lists by ``name_key``."""

    catalog: Catalog
    lists: dict[str, tuple[UUID, str]] = field(default_factory=dict)

    def class_named(self, name: str) -> tuple[UUID, str] | None:
        found = self.catalog.find(name)
        return (found.id, found.name) if found else None

    def list_named(self, name: str) -> tuple[UUID, str] | None:
        return self.lists.get(name_key(name))


async def names_of(db: AsyncSession, workspace_id: UUID) -> Names:
    lists = await db.execute(
        select(ThingList.name_key, ThingList.id, ThingList.name).where(
            ThingList.workspace_id == workspace_id
        )
    )
    return Names(
        await load_catalog(db, workspace_id), {key: (id_, name) for key, id_, name in lists}
    )


# -- one search ---------------------------------------------------------------


@dataclass(frozen=True)
class _Path:
    """``server.ram`` at ``spans``, each part's place in the text."""

    parts: tuple[str, str]
    spans: tuple[Span, Span]

    def named(self, names: Names) -> tuple[UUID, ...] | None:
        """The class (or built-in section) and the field it names."""

        try:
            found = resolve(names.catalog, *self.parts, _NOWHERE, _NOWHERE).found
        except QueryError:
            return None
        return None if found is None else (found[0].id, found[1].id)


@dataclass(frozen=True)
class _Values:
    """The names after ``class:`` or ``list:``: one, or each of ``a|b``."""

    key: str  # ``class`` or ``list``
    written: str  # ``class:``, ``List=``: the term up to its value
    values: tuple[str, ...]
    spans: tuple[Span, ...]
    quoted: bool
    term: Span

    def lookup(self, names: Names) -> Callable[[str], tuple[UUID, str] | None]:
        return names.class_named if self.key == "class" else names.list_named


def _path_at(text: str, start: int) -> _Path | None:
    """The path ``text`` (``server.ram``, ``sum(server.ram)``) is, where it
    stands from ``start``."""

    total = TOTAL.fullmatch(text)
    if total is not None:
        start, text = start + total.start(1), total.group(1)
    first, dot, second = text.partition(".")
    if not dot:
        return None
    at = start + len(first) + 1
    return _Path((first, second), (Span(start, at - 1), Span(at, at + len(second))))


def _sort_path(value: str, start: int) -> _Path | None:
    path, colon, direction = value.rpartition(":")
    if not colon or direction.casefold() not in _DIRECTIONS:
        path = value
    return _path_at(path, start)


def _references(text: str) -> Iterator[_Path | _Values]:
    """Each place ``text`` names a class, a field or a list, in order. Raises
    ``QueryError`` for one that does not read."""

    node = parse(text)
    for item in walk(node) if node is not None else ():
        if not isinstance(item, Condition):
            continue
        if len(item.key) == 2:
            yield _Path((item.key[0], item.key[1]), (item.key_spans[0], item.key_spans[1]))
        other = field_named(item)
        if other is not None and len(other.key) == 2:
            # ``quantity<consumable.keep``: the field its value names.
            yield _Path((other.key[0], other.key[1]), (other.key_spans[0], other.key_spans[1]))
        if len(item.key) != 1 or item.total or item.value is None or item.value_span is None:
            continue
        about, span = KEYS.get(item.key[0].casefold()), item.value_span
        quoted = span.end - span.start != len(item.value)
        if about == "sort":
            path = _sort_path(item.value, span.start + (1 if quoted else 0))
            if path is not None:
                yield path
        elif about in ("class", "list"):
            values = (item.value,) if quoted else tuple(item.value.split("|"))
            spans, at = [], span.start
            for value in values:
                end = span.end if quoted else at + len(value)
                spans.append(Span(at, end))
                at = end + 1
            written = text[item.span.start : span.start]
            yield _Values(about, written, values, tuple(spans), quoted, item.span)


def _named(text: str, names: Names) -> list[tuple[UUID, ...] | None]:
    """What each reference of ``text`` names, in order; ``None`` for nothing."""

    out: list[tuple[UUID, ...] | None] = []
    for item in _references(text):
        if isinstance(item, _Path):
            out.append(item.named(names))
            continue
        find = item.lookup(names)
        for value in item.values:
            found = find(value)
            out.append((found[0],) if found else None)
    return out


def _quote(name: str) -> str:
    escaped = name.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _plain(name: str) -> bool:
    return _WORD.fullmatch(name) is not None and name.casefold() != "any"


@dataclass(frozen=True)
class Renamed:
    """The new names, by the id of what has them."""

    classes: dict[UUID, str]
    fields: dict[UUID, str]
    lists: dict[UUID, str]

    def __bool__(self) -> bool:
        return bool(self.classes or self.fields or self.lists)

    def _path(self, path: _Path, before: Names) -> Iterator[tuple[Span, str]]:
        named = path.named(before)
        if named is None:
            return
        for id_, new, span in zip(named, (self.classes, self.fields), path.spans, strict=True):
            if id_ in new:
                yield span, ref_key(new[id_])

    def _values(self, item: _Values, before: Names) -> Iterator[tuple[Span, str]]:
        find = item.lookup(before)
        new = self.classes if item.key == "class" else self.lists
        found = [find(value) for value in item.values]
        names = [new.get(one[0]) if one else None for one in found]
        if not any(names):
            return
        if len(names) == 1:
            (name,) = names
            assert name is not None
            written = name if _plain(name) and not item.quoted else _quote(name)
            yield item.spans[0], written
            return
        if item.key == "class":
            # ``class:server|memory_module``: how the search writes a name in one word.
            names = [name if name is None or _plain(name) else ref_key(name) for name in names]
        if all(name is None or _plain(name) for name in names):
            for span, name in zip(item.spans, names, strict=True):
                if name is not None:
                    yield span, name
            return
        # A list's name is found whole, and quotes do not go beside ``|``.
        terms = [
            item.written + (value if name is None else name if _plain(name) else _quote(name))
            for value, name in zip(item.values, names, strict=True)
        ]
        yield item.term, f"({' OR '.join(terms)})"

    def search(self, text: str, before: Names, after: Names) -> str:
        """``text`` with the new names; as it was where it names none of them,
        does not read, or would not name the same things."""

        try:
            changes = [
                change
                for item in _references(text)
                for change in (
                    self._path(item, before)
                    if isinstance(item, _Path)
                    else self._values(item, before)
                )
            ]
            if not changes:
                return text
            out = _changed(text, changes)
            was, now = _named(text, before), _named(out, after)
            if len(was) == len(now) and all(
                old is None or old == new for old, new in zip(was, now, strict=True)
            ):
                return out
        except QueryError:
            pass
        return text

    def path(self, text: str, before: Names, after: Names) -> str:
        """A column or a card's field (``server.ram``, ``sum(server.ram)``)
        with the new names, as ``search`` does a search."""

        path = _path_at(text, 0)
        if path is None:
            return text
        changes = list(self._path(path, before))
        out = _changed(text, changes)
        again = _path_at(out, 0)
        same = again is not None and again.named(after) == path.named(before)
        return out if changes and same else text


def _changed(text: str, changes: list[tuple[Span, str]]) -> str:
    for span, new in sorted(changes, key=lambda change: change[0].start, reverse=True):
        text = text[: span.start] + new + text[span.end :]
    return text


def renamed(before: Names, after: Names) -> Renamed:
    """What the search calls by another name now."""

    def refs(names: Names):
        classes = {ref.id: ref for ref in names.catalog.named.values()}
        sections = {ref.id: ref for ref in names.catalog.sections.values()}
        fields = {
            item.id: item for ref in (classes | sections).values() for item in ref.fields.values()
        }
        return classes, fields

    old_classes, old_fields = refs(before)
    new_classes, new_fields = refs(after)

    def changed(old: dict, new: dict) -> dict[UUID, str]:
        return {
            id_: new[id_].name
            for id_ in old.keys() & new.keys()
            if ref_key(old[id_].name) != ref_key(new[id_].name)
        }

    old_lists = {id_: key for key, (id_, _name) in before.lists.items()}
    return Renamed(
        changed(old_classes, new_classes),
        changed(old_fields, new_fields),
        {
            id_: name
            for key, (id_, name) in after.lists.items()
            if id_ in old_lists and old_lists[id_] != key
        },
    )


# -- the workspace's ------------------------------------------------------------


async def follow_renames(db: AsyncSession, workspace_id: UUID, before: Names) -> None:
    """Write every stored search of the workspace with the names as they are
    now. ``before``: ``names_of`` read before the change. The caller holds the
    tree lock, which also orders two renames, has flushed the change, and
    commits it with this."""

    after = await names_of(db, workspace_id)
    new = renamed(before, after)
    if not new:
        return

    def search(text: str | None) -> str | None:
        return new.search(text, before, after) if text else text

    def path(text: str | None) -> str | None:
        return new.path(text, before, after) if text else text

    def paths(columns: list | None) -> list:
        return [new.path(column, before, after) for column in columns or []]

    def rewrite(row, **how: Callable) -> None:
        for name, write in how.items():
            old = getattr(row, name)
            if (now := write(old)) != old:
                setattr(row, name, now)

    async def rows(model):
        # Locked, so that an edit saved at this moment is not written over;
        # in one order, so that two renames do not wait on each other.
        return await db.scalars(
            select(model)
            .where(model.workspace_id == workspace_id)
            .order_by(model.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    for the_list in await rows(ThingList):
        rewrite(the_list, q=search, sort_field=path, columns=paths, pins=paths)
    for rule in await rows(MaintenanceRule):
        rewrite(rule, q=search)
    await lock_dashboards(db, workspace_id)
    for card in await rows(DashboardCard):
        rewrite(card, query=search, field=path)
    for tile in await rows(DashboardTile):
        rewrite(tile, query=search, field=path, note_query=search)
    # The tree lock is this row's: no other write of it is under way.
    default = await db.scalar(select(Workspace.default_search).where(Workspace.id == workspace_id))
    if default and (now := search(default)) != default:
        await db.execute(
            Workspace.__table__.update()
            .where(Workspace.id == workspace_id)
            .values(default_search=now)
        )
    await db.flush()
