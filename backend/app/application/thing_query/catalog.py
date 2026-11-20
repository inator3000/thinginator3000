"""The names a query may use: a workspace's classes and their fields, read
once per query, so that a name resolves only within that workspace."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.thing_query.syntax import Condition, Node, QueryError, parse, walk
from app.contracts.currencies import is_currency
from db.models import ClassField, Thing, ThingClass, ThingClassLink, ThingList, name_key

# What a key name cannot hold: anything but letters, digits, ``_`` and ``-``.
_NOT_NAME = re.compile(r"[^\w-]+", re.UNICODE)


def ref_key(name: str) -> str:
    """How a query names a class or field: any case, every run of spaces or
    punctuation written as one ``_`` (``memory_module`` for "Memory module",
    ``size_in`` for "Size (in)", ``node_js_box`` for "Node.js box")."""

    return "_".join(part for part in _NOT_NAME.split(name_key(name)) if part)


def named_classes(text: str | None) -> set[str]:
    """The classes a query names (``class:server|switch``, ``server.ram``), by
    ``ref_key``; none for one that does not read."""

    try:
        node = parse(text) if text else None
    except QueryError:
        return set()
    names: set[str] = set()
    for item in walk(node) if node is not None else ():
        if not isinstance(item, Condition):
            continue
        if len(item.key) == 2:
            names.add(ref_key(item.key[0]))
        elif item.key[0].casefold() == "class" and item.value and item.value_span:
            # Quoted: one name; else ``a|b``.
            quoted = item.value_span.end - item.value_span.start != len(item.value)
            parts = [item.value] if quoted else item.value.split("|")
            names.update(ref_key(part) for part in parts if part.strip())
    return names


def path_class(path: str | None) -> str | None:
    """The class a column or sort field names (``server.ram``), by ``ref_key``."""

    if path is None or "." not in path:
        return None
    return ref_key(path.partition(".")[0])


@dataclass(frozen=True)
class FieldRef:
    id: UUID
    name: str
    # ``text``, ``number``, ``url`` or ``item`` (a slot).
    type: str
    unit: str | None


@dataclass(frozen=True)
class ClassRef:
    id: UUID
    name: str
    # By ``ref_key``, in the class's field order.
    fields: dict[str, FieldRef] = field(default_factory=dict)
    # A built-in class's key (``details``, ``purchase``); ``None`` for a class.
    section: str | None = None

    def find_field(self, name: str) -> FieldRef | None:
        return self.fields.get(ref_key(name))

    def carried(self, workspace_id: UUID) -> ColumnElement[bool]:
        """A Thing has this class: applied, or, for a built-in one, its block shown."""

        if self.section == "details":
            return Thing.details_shown.is_(True)
        if self.section == "purchase":
            return Thing.purchase_shown.is_(True)
        return Thing.id.in_(
            select(ThingClassLink.thing_id).where(
                ThingClassLink.workspace_id == workspace_id, ThingClassLink.class_id == self.id
            )
        )


@dataclass(frozen=True)
class ListRef:
    """A list a query names: a static one's items, or a dynamic one's search
    (read) and filters."""

    id: UUID
    name: str
    static: bool
    node: Node | None = None
    status: str | None = None
    place_id: UUID | None = None
    tag: str | None = None
    # Why a dynamic list's saved search no longer reads, if it does not.
    problem: str | None = None


@dataclass(frozen=True)
class Catalog:
    # By ``ref_key``; built-in classes (Details, Purchase & warranty) are not named.
    classes: dict[str, ClassRef] = field(default_factory=dict)
    # The built-in classes the workspace has changed, by key, with their added fields.
    sections: dict[str, ClassRef] = field(default_factory=dict)
    # Codes Things here are priced in that are no ISO 4217 code (saved before
    # only those were taken): a search can still name them.
    currencies: frozenset[str] = frozenset()
    # The lists a query names (``list:``), by ``name_key``.
    lists: dict[str, ListRef] = field(default_factory=dict)

    def find(self, name: str) -> ClassRef | None:
        return self.classes.get(ref_key(name))


async def load_catalog(db: AsyncSession, workspace_id: UUID) -> Catalog:
    rows = (
        await db.execute(
            select(ThingClass, ClassField)
            .outerjoin(
                ClassField,
                (ClassField.class_id == ThingClass.id)
                & (ClassField.workspace_id == ThingClass.workspace_id),
            )
            .where(ThingClass.workspace_id == workspace_id)
            .order_by(ThingClass.name_key, ThingClass.id, ClassField.position)
        )
    ).all()
    classes: dict[str, ClassRef] = {}
    sections: dict[str, ClassRef] = {}
    for thing_class, class_field in rows:
        builtin = thing_class.builtin_key
        named = sections if builtin is not None else classes
        key = builtin if builtin is not None else ref_key(thing_class.name)
        ref = named.get(key)
        if ref is None:
            ref = ClassRef(thing_class.id, thing_class.name, section=builtin)
            named[key] = ref
        if ref.id != thing_class.id or class_field is None:
            # Two names that read the same: the first, by name, wins.
            continue
        ref.fields.setdefault(
            ref_key(class_field.name),
            FieldRef(class_field.id, class_field.name, class_field.field_type, class_field.unit),
        )
    return Catalog(classes, sections)


async def stored_currencies(db: AsyncSession, workspace_id: UUID) -> frozenset[str]:
    """The codes the workspace's Things are priced in that are no ISO 4217 code."""

    codes = await db.scalars(
        select(Thing.currency)
        .where(Thing.workspace_id == workspace_id, Thing.currency.is_not(None))
        .distinct()
    )
    return frozenset(code for code in codes if code is not None and not is_currency(code))


async def load_lists(db: AsyncSession, workspace_id: UUID, names: set[str]) -> dict[str, ListRef]:
    """The workspace's lists of these names (by ``name_key``), each dynamic
    one's search read."""

    if not names:
        return {}
    rows = await db.scalars(
        select(ThingList).where(
            ThingList.workspace_id == workspace_id, ThingList.name_key.in_(sorted(names))
        )
    )
    out: dict[str, ListRef] = {}
    for the_list in rows:
        static = the_list.kind == "static"
        node, problem = None, None
        if not static and the_list.q:
            try:
                node = parse(the_list.q)
            except QueryError as error:
                problem = error.message
        out[the_list.name_key] = ListRef(
            the_list.id,
            the_list.name,
            static,
            node,
            the_list.status,
            the_list.place_id,
            the_list.tag,
            problem,
        )
    return out
