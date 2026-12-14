"""Read-only questions about slots and class fields: the Things that could
fill a slot, and how a class's fields are used across the workspace (the
class editor's checks before a field changes or goes).
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.things import presenters, tree
from app.application.things.queries import get_owned_thing, text_matches
from app.application.things.slots import slot_field
from app.contracts.things import ThingStatus
from db.models import ClassField, Thing, ThingClassLink, ThingFieldValue, ThingSlotOverride

CANDIDATES_PER_GROUP = 50


async def candidates(
    thing_id: UUID,
    field_id: UUID,
    q: str | None,
    workspace: OperationContext,
    db: AsyncSession,
) -> dict:
    """Things that could fill a slot: those loose inside the Thing first (no
    move, only the slot), then those of any accepted class, then the rest.
    The Thing itself, the Things it sits in, and those already in this slot
    are left out.

    In each group the stock comes first: a Thing of several (a pack, one of
    which is split off, even from another slot: nothing moves out whole),
    then those in no slot, and last single Things in another Thing's slot,
    which filling takes out of it; then by name. The order is
    the query's, so a group cut at ``CANDIDATES_PER_GROUP`` keeps the stock."""

    workspace_id = workspace.workspace_id
    thing = await get_owned_thing(db, workspace_id, thing_id)
    _cls, item, _classes = await slot_field(db, workspace_id, thing.id, field_id)
    excluded = {thing.id, *await tree.ancestor_ids(db, workspace_id, thing.id)}
    # A gone Thing is nowhere to install: not offered from any group.
    base: Select = select(Thing).where(
        Thing.workspace_id == workspace_id,
        Thing.id.not_in(excluded),
        Thing.status != ThingStatus.GONE.value,
        or_(
            Thing.parent_id.is_(None),
            Thing.parent_id != thing.id,
            Thing.slot_field_id.is_(None),
            Thing.slot_field_id != item.id,
        ),
    )
    if q and q.strip():
        base = base.where(or_(*text_matches(q, Thing.manufacturer, Thing.model)))
    # Loose inside: the parent is this Thing and no slot holds it (a Thing in
    # another of its slots moves, and lists with the rest).
    loose_inside = and_(Thing.parent_id == thing.id, Thing.slot_field_id.is_(None))
    elsewhere = or_(
        Thing.parent_id.is_(None),
        Thing.parent_id != thing.id,
        Thing.slot_field_id.is_not(None),
    )
    of_class = select(ThingClassLink.thing_id).where(
        ThingClassLink.workspace_id == workspace_id,
        ThingClassLink.class_id.in_(item.accepts_class_ids),
    )

    async def rows(statement: Select) -> list[Thing]:
        return list(
            (
                await db.execute(
                    statement.options(selectinload(Thing.tags))
                    .order_by(
                        case((Thing.quantity > 1, 0), else_=1),
                        case((Thing.slot_field_id.is_(None), 0), else_=1),
                        Thing.name_key,
                        Thing.id,
                    )
                    .limit(CANDIDATES_PER_GROUP)
                )
            ).scalars()
        )

    inside = await rows(base.where(loose_inside))
    accepted: list[Thing] = []
    if item.accepts_class_ids:
        accepted = await rows(base.where(elsewhere, Thing.id.in_(of_class)))
        others = await rows(base.where(elsewhere, Thing.id.not_in(of_class)))
    else:
        others = await rows(base.where(elsewhere))
    summaries = {
        summary["id"]: summary
        for summary in await presenters.summaries(db, workspace_id, inside + accepted + others)
    }
    slot_ids = {c.slot_field_id for c in inside + accepted + others if c.slot_field_id}
    slot_names: dict[UUID, str] = {}
    if slot_ids:
        slot_names = dict(
            (
                await db.execute(
                    select(ClassField.id, ClassField.name).where(
                        ClassField.workspace_id == workspace_id, ClassField.id.in_(slot_ids)
                    )
                )
            ).all()
        )

    def out(candidate: Thing) -> dict:
        stays = candidate.parent_id == thing.id and candidate.slot_field_id is None
        return {
            "thing": summaries[candidate.id],
            "will_move": candidate.parent_id is not None and not stays,
            "slot_name": slot_names.get(candidate.slot_field_id)
            if candidate.slot_field_id
            else None,
        }

    return {
        "accepts_classes": await presenters.accepted_refs(db, workspace_id, item),
        "inside": [out(candidate) for candidate in inside],
        "accepted": [out(candidate) for candidate in accepted],
        "others": [out(candidate) for candidate in others],
    }


async def fullest_slots(
    db: AsyncSession, workspace_id: UUID, field_ids: list[UUID]
) -> dict[UUID, int]:
    """For each item field, the most Things one parent holds in it, among the
    parents that keep the class's limits (an override has its own max)."""

    if not field_ids:
        return {}
    own_limits = select(ThingSlotOverride.thing_id).where(
        ThingSlotOverride.workspace_id == workspace_id,
        ThingSlotOverride.field_id == Thing.slot_field_id,
    )
    per_parent = (
        select(Thing.slot_field_id.label("field_id"), func.count().label("count"))
        .where(
            Thing.workspace_id == workspace_id,
            Thing.slot_field_id.in_(field_ids),
            Thing.parent_id.not_in(own_limits),
        )
        .group_by(Thing.slot_field_id, Thing.parent_id)
        .subquery()
    )
    rows = await db.execute(
        select(per_parent.c.field_id, func.max(per_parent.c.count)).group_by(per_parent.c.field_id)
    )
    return dict(rows.all())


async def field_usage(
    db: AsyncSession, workspace_id: UUID, field_ids: list[UUID]
) -> dict[UUID, tuple[int, int]]:
    """``(values_count, slotted_count)`` of each field."""

    usage = dict.fromkeys(field_ids, (0, 0))
    if not field_ids:
        return usage
    values = dict(
        (
            await db.execute(
                select(ThingFieldValue.field_id, func.count())
                .where(
                    ThingFieldValue.workspace_id == workspace_id,
                    ThingFieldValue.field_id.in_(field_ids),
                )
                .group_by(ThingFieldValue.field_id)
            )
        ).all()
    )
    slotted = dict(
        (
            await db.execute(
                select(Thing.slot_field_id, func.count())
                .where(Thing.workspace_id == workspace_id, Thing.slot_field_id.in_(field_ids))
                .group_by(Thing.slot_field_id)
            )
        ).all()
    )
    return {field_id: (values.get(field_id, 0), slotted.get(field_id, 0)) for field_id in field_ids}


async def things_with_values(
    db: AsyncSession, workspace_id: UUID, field_ids: list[UUID]
) -> list[tuple[UUID, UUID]]:
    """``(thing_id, field_id)`` of every value stored in ``field_ids``."""

    if not field_ids:
        return []
    return [
        tuple(row)
        for row in await db.execute(
            select(ThingFieldValue.thing_id, ThingFieldValue.field_id).where(
                and_(
                    ThingFieldValue.workspace_id == workspace_id,
                    ThingFieldValue.field_id.in_(field_ids),
                )
            )
        )
    ]
