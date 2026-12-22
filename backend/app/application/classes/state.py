"""What the classes applied to Things say about them: values, slots, what is missing.

Loaded for many Things at once (a list page, a slot's children), in a fixed
number of queries whatever their count.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from app.application.batches import batches
from app.application.classes.values import number_text
from db.models import (
    ClassField,
    Thing,
    ThingClass,
    ThingClassLink,
    ThingFieldValue,
    ThingSlotOverride,
)

# The flag of ``Thing`` that shows each built-in class.
BUILTIN_FLAGS = {"details": "details_shown", "purchase": "purchase_shown"}


@dataclass
class ThingClasses:
    """The classes applied to one Thing and how it fills them."""

    classes: list[ThingClass] = field(default_factory=list)
    # Those of ``classes`` it carries because another of them extends them
    # (``lineage``): shown under that one, never on their own.
    inherited: set[UUID] = field(default_factory=set)
    # The workspace's rows of the built-in classes the Thing shows: their
    # custom fields apply like a class's, with no link to the Thing.
    builtin: list[ThingClass] = field(default_factory=list)
    values: dict[UUID, ThingFieldValue] = field(default_factory=dict)
    overrides: dict[UUID, ThingSlotOverride] = field(default_factory=dict)
    # Things in each of its slots.
    slot_counts: dict[UUID, int] = field(default_factory=dict)

    def limits(self, item: ClassField) -> tuple[int, int | None]:
        override = self.overrides.get(item.id)
        if override is not None:
            return override.min_count, override.max_count
        return item.min_count, item.max_count

    def value_text(self, item: ClassField) -> str | None:
        value = self.values.get(item.id)
        if value is None:
            return None
        if item.field_type == "number":
            return number_text(value.number_value) if value.number_value is not None else None
        return value.text_value

    def is_missing(self, item: ClassField) -> bool:
        if item.field_type == "item":
            return self.slot_counts.get(item.id, 0) < self.limits(item)[0]
        return item.required and self.value_text(item) is None

    def own(self) -> list[ThingClass]:
        """The classes the Thing was given, in order (not the inherited ones)."""

        return [cls for cls in self.classes if cls.id not in self.inherited]

    def lineage(self, cls: ThingClass) -> list[ThingClass]:
        """``cls`` and the classes it extends that the Thing carries, root first."""

        by_id = {other.id: other for other in self.classes}
        chain = [cls]
        while chain[-1].parent_id in by_id and by_id[chain[-1].parent_id] not in chain:
            chain.append(by_id[chain[-1].parent_id])
        return chain[::-1]

    def applied(self) -> list[ThingClass]:
        return [*self.builtin, *self.classes]

    def missing_required(self) -> list[str]:
        return [item.name for cls in self.applied() for item in cls.fields if self.is_missing(item)]

    def field(self, field_id: UUID) -> tuple[ThingClass, ClassField] | None:
        for cls in self.applied():
            for item in cls.fields:
                if item.id == field_id:
                    return cls, item
        return None


async def load(
    db: AsyncSession, workspace_id: UUID, thing_ids: Iterable[UUID], *, fresh: bool = False
) -> dict[UUID, ThingClasses]:
    """The Things' classes, values and overrides. ``fresh`` reads them past
    the session's identity map: a re-read under a lock must see what another
    request changed since this session loaded them, not its own old copies."""

    fresh_options = {"populate_existing": True} if fresh else {}
    ids = list(dict.fromkeys(thing_ids))
    result = {thing_id: ThingClasses() for thing_id in ids}
    if not ids:
        return result
    links = [
        link
        for batch in batches(ids)
        for link in await db.execute(
            select(ThingClassLink.thing_id, ThingClassLink.class_id, ThingClassLink.inherited)
            .where(ThingClassLink.workspace_id == workspace_id, ThingClassLink.thing_id.in_(batch))
            .order_by(ThingClassLink.thing_id, ThingClassLink.position)
        )
    ]
    classes = await classes_by_id(
        db, workspace_id, {class_id for _thing, class_id, _inherited in links}, fresh=fresh
    )
    for thing_id, class_id, inherited in links:
        result[thing_id].classes.append(classes[class_id])
        if inherited:
            result[thing_id].inherited.add(class_id)
    rows = [row for row in (await builtin_rows(db, workspace_id)).values() if row.fields]
    for batch in batches(ids) if rows else ():
        for thing_id, *shown in await db.execute(
            select(
                Thing.id, *(getattr(Thing, BUILTIN_FLAGS[row.builtin_key]) for row in rows)
            ).where(Thing.workspace_id == workspace_id, Thing.id.in_(batch))
        ):
            result[thing_id].builtin = [row for row, on in zip(rows, shown, strict=True) if on]
    if not links and not any(classes.builtin for classes in result.values()):
        return result
    for batch in batches(ids):
        await _load_filled(db, workspace_id, batch, result, fresh_options)
    return result


async def _load_filled(
    db: AsyncSession,
    workspace_id: UUID,
    ids: list[UUID],
    result: dict[UUID, ThingClasses],
    fresh_options: dict,
) -> None:
    """How ``ids`` fill their classes: values, slot limits, Things in slots."""

    for value in (
        await db.execute(
            select(ThingFieldValue)
            .where(ThingFieldValue.workspace_id == workspace_id, ThingFieldValue.thing_id.in_(ids))
            .execution_options(**fresh_options)
        )
    ).scalars():
        result[value.thing_id].values[value.field_id] = value
    for override in (
        await db.execute(
            select(ThingSlotOverride)
            .where(
                ThingSlotOverride.workspace_id == workspace_id, ThingSlotOverride.thing_id.in_(ids)
            )
            .execution_options(**fresh_options)
        )
    ).scalars():
        result[override.thing_id].overrides[override.field_id] = override
    for parent_id, field_id, count in await db.execute(
        select(Thing.parent_id, Thing.slot_field_id, func.count())
        .where(
            Thing.workspace_id == workspace_id,
            Thing.parent_id.in_(ids),
            Thing.slot_field_id.is_not(None),
        )
        .group_by(Thing.parent_id, Thing.slot_field_id)
    ):
        result[parent_id].slot_counts[field_id] = count


async def builtin_rows(db: AsyncSession, workspace_id: UUID) -> dict[str, ThingClass]:
    """The workspace's rows of the built-in classes (with their fields), by
    key; a class it never changed has none."""

    rows = (
        await db.execute(
            select(ThingClass)
            .options(selectinload(ThingClass.fields))
            .where(ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_not(None))
            .execution_options(populate_existing=True)
        )
    ).scalars()
    found = {row.builtin_key: row for row in rows}
    return {key: found[key] for key in BUILTIN_FLAGS if key in found}


async def hidden_columns(db: AsyncSession, workspace_id: UUID) -> list[str]:
    """The built-in fields (``Thing`` columns) the workspace's pages leave out."""

    hidden = dict(
        (
            await db.execute(
                select(ThingClass.builtin_key, ThingClass.hidden_columns).where(
                    ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_not(None)
                )
            )
        ).all()
    )
    return [column for key in BUILTIN_FLAGS for column in hidden.get(key) or []]


async def classes_by_id(
    db: AsyncSession, workspace_id: UUID, class_ids: Iterable[UUID], *, fresh: bool = False
) -> dict[UUID, ThingClass]:
    ids = list(class_ids)
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(ThingClass)
            .options(selectinload(ThingClass.fields))
            .where(ThingClass.workspace_id == workspace_id, ThingClass.id.in_(ids))
            .execution_options(**({"populate_existing": True} if fresh else {}))
        )
    ).scalars()
    return {cls.id: cls for cls in rows}


async def class_ids_of(
    db: AsyncSession, workspace_id: UUID, thing_ids: Iterable[UUID]
) -> dict[UUID, set[UUID]]:
    ids = list(thing_ids)
    result: dict[UUID, set[UUID]] = {thing_id: set() for thing_id in ids}
    if not ids:
        return result
    for thing_id, class_id in await db.execute(
        select(ThingClassLink.thing_id, ThingClassLink.class_id).where(
            ThingClassLink.workspace_id == workspace_id, ThingClassLink.thing_id.in_(ids)
        )
    ):
        result[thing_id].add(class_id)
    return result


def needs_attention_clause(workspace_id: UUID):
    """True for a Thing with a required field left empty or a slot short of its
    minimum: the SQL twin of ``ThingClasses.missing_required``. The inner
    queries name ``Thing`` explicitly: two levels down, SQLAlchemy would add
    a second ``things`` to their FROM instead of correlating."""

    link = aliased(ThingClassLink)
    item = aliased(ClassField)
    value = aliased(ThingFieldValue)
    override = aliased(ThingSlotOverride)
    child = aliased(Thing)
    empty_required = exists(
        select(1)
        .select_from(link)
        .join(item, and_(item.class_id == link.class_id, item.workspace_id == link.workspace_id))
        .where(
            link.workspace_id == workspace_id,
            link.thing_id == Thing.id,
            item.field_type != "item",
            item.required.is_(True),
            ~exists(
                select(1)
                .where(
                    value.workspace_id == workspace_id,
                    value.thing_id == Thing.id,
                    value.field_id == item.id,
                )
                .correlate(Thing, item)
            ),
        )
    )
    in_slot = (
        select(func.count())
        .select_from(child)
        .where(
            child.workspace_id == workspace_id,
            child.parent_id == Thing.id,
            child.slot_field_id == item.id,
        )
        .correlate(Thing, item)
        .scalar_subquery()
    )
    short_slot = exists(
        select(1)
        .select_from(link)
        .join(item, and_(item.class_id == link.class_id, item.workspace_id == link.workspace_id))
        .outerjoin(
            override,
            and_(
                override.workspace_id == workspace_id,
                override.thing_id == Thing.id,
                override.field_id == item.id,
            ),
        )
        .where(
            link.workspace_id == workspace_id,
            link.thing_id == Thing.id,
            item.field_type == "item",
            func.coalesce(override.min_count, item.min_count) > in_slot,
        )
    )
    builtin = aliased(ThingClass)
    builtin_item = aliased(ClassField)
    builtin_value = aliased(ThingFieldValue)
    empty_builtin = exists(
        select(1)
        .select_from(builtin)
        .join(
            builtin_item,
            and_(
                builtin_item.class_id == builtin.id,
                builtin_item.workspace_id == builtin.workspace_id,
            ),
        )
        .where(
            builtin.workspace_id == workspace_id,
            or_(
                *(
                    and_(builtin.builtin_key == key, getattr(Thing, flag).is_(True))
                    for key, flag in BUILTIN_FLAGS.items()
                )
            ),
            builtin_item.required.is_(True),
            ~exists(
                select(1)
                .where(
                    builtin_value.workspace_id == workspace_id,
                    builtin_value.thing_id == Thing.id,
                    builtin_value.field_id == builtin_item.id,
                )
                .correlate(Thing, builtin_item)
            ),
        )
    )
    return empty_required | short_slot | empty_builtin
