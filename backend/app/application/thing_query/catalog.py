"""The names a query may use: a workspace's classes and their fields, read
once per query, so that a name resolves only within that workspace."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.thing_query.syntax import Condition, Node, QueryError, field_named, parse, walk
from app.contracts.classes import ref_key
from app.contracts.currencies import is_currency
from db.models import ClassField, Thing, ThingClass, ThingClassLink, ThingList, name_key


def named_classes(text: str | None) -> set[str]:
    """The classes a query names (``class:server|switch``, ``server.ram``,
    ``sort:server.ram:desc``), by ``ref_key``; none for one that does not read."""

    try:
        node = parse(text) if text else None
    except QueryError:
        return set()
    names: set[str] = set()
    for item in walk(node) if node is not None else ():
        if not isinstance(item, Condition):
            continue
        other = field_named(item)
        if other is not None and len(other.key) == 2:
            # ``quantity<consumable.keep``: the class of the field it compares with.
            names.add(ref_key(other.key[0]))
        if len(item.key) == 2:
            names.add(ref_key(item.key[0]))
        elif item.key[0].casefold() == "class" and item.value and item.value_span:
            # Quoted: one name; else ``a|b``.
            quoted = item.value_span.end - item.value_span.start != len(item.value)
            parts = [item.value] if quoted else item.value.split("|")
            names.update(ref_key(part) for part in parts if part.strip())
        elif item.key[0].casefold() == "sort" and item.value:
            path, colon, direction = item.value.rpartition(":")
            named = path_class(
                path if colon and direction.casefold() in ("asc", "desc") else item.value
            )
            if named is not None:
                names.add(named)
    return names


def path_class(path: str | None) -> str | None:
    """The class a column or sort field names (``server.ram``,
    ``sum(server.ram)``), by ``ref_key``."""

    if path is not None and path.endswith(")"):
        for name in ("sum(", "total("):
            if path[: len(name)].casefold() == name:
                path = path[len(name) : -1]
                break
    if path is None or "." not in path:
        return None
    return ref_key(path.partition(".")[0])


@dataclass(frozen=True)
class FieldRef:
    id: UUID
    name: str
    # ``text``, ``number``, ``url``, ``date``, ``choice``, ``boolean`` or ``item`` (a slot).
    type: str
    unit: str | None
    # ``choice``: its options, in order.
    options: tuple[str, ...] = ()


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
    # Classes by ``name_key``: two saved before names the search reads as one
    # were refused each stay reachable by their own name (``class:"Node.js box"``).
    named: dict[str, ClassRef] = field(default_factory=dict)

    def find(self, name: str) -> ClassRef | None:
        return self.named.get(name_key(name)) or self.classes.get(ref_key(name))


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
    named: dict[str, ClassRef] = {}
    by_id: dict[UUID, ClassRef] = {}
    for thing_class, class_field in rows:
        builtin = thing_class.builtin_key
        ref = by_id.get(thing_class.id)
        if ref is None:
            ref = by_id[thing_class.id] = ClassRef(
                thing_class.id, thing_class.name, section=builtin
            )
            if builtin is not None:
                sections.setdefault(builtin, ref)
            else:
                # Two names that read the same: the first, by name, wins.
                classes.setdefault(ref_key(thing_class.name), ref)
                named.setdefault(name_key(thing_class.name), ref)
        if class_field is None:
            continue
        ref.fields.setdefault(
            ref_key(class_field.name),
            FieldRef(
                class_field.id,
                class_field.name,
                class_field.field_type,
                class_field.unit,
                tuple(class_field.options or ()),
            ),
        )
    return Catalog(classes, sections, named=named)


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
