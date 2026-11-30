"""Things named by their class's template: the names kept in step with it.

A Thing whose name nobody typed (``name_is_auto``) is named by the template
of its first class (``thing_class_links.position``; ``name_templates``). The
name is stored like a typed one (``things.name``), so search, sort, cursors,
labels, History and exports read it as they read any other.

A save of the Thing recomputes it in the same transaction (``refresh``).
A change of a class (its name, template or fields) can rename every Thing of
it: those are marked (``name_stale``, one statement) and renamed in the
background (``refresh_stale``), in batches of ``BATCH`` per transaction,
under the workspace's tree lock, with no History entry and no change of
``updated_at``.
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.attributes import flag_modified

from app.application.classes import state
from app.application.things import tree
from app.contracts import name_templates
from app.contracts.name_templates import FieldSpec, token_key
from db.models import Thing, ThingClass, ThingClassLink

BATCH = 200


def field_specs(cls: ThingClass) -> list[FieldSpec]:
    return [
        FieldSpec(item.name, item.field_type, item.unit)
        for item in cls.fields
        if item.field_type in name_templates.NAMED_TYPES
    ]


def name_for(thing: Thing, classes: state.ThingClasses) -> str:
    """The name the template of the Thing's first class of its own gives it:
    that class's template, else the nearest class it extends that has one
    (``{class}`` is still the first class's name); the fields of the classes
    it extends name too."""

    own = classes.own()
    first = own[0] if own else None
    chain = classes.lineage(first) if first is not None else []
    template = next((cls.name_template for cls in reversed(chain) if cls.name_template), None)
    fields: dict = {}
    for cls in reversed(chain):
        for item in cls.fields:
            if item.field_type not in name_templates.NAMED_TYPES:
                continue
            spec = FieldSpec(item.name, item.field_type, item.unit)
            fields.setdefault(token_key(item.name), (spec, classes.value_text(item)))
    return name_templates.render(
        template,
        first.name if first is not None else None,
        lambda column: getattr(thing, column),
        fields,
    )


async def refresh(
    db: AsyncSession, workspace_id: UUID, thing_ids: Iterable[UUID], *, touch: bool = True
) -> dict[UUID, str]:
    """Recompute the names of the auto-named Things among ``thing_ids``;
    returns the ones that changed (id → new name). ``touch=False`` leaves
    ``updated_at`` as it was (a rename nobody made)."""

    ids = list(dict.fromkeys(thing_ids))
    if not ids:
        return {}
    await db.flush()
    things = list(
        (
            await db.execute(
                select(Thing)
                .where(
                    Thing.workspace_id == workspace_id,
                    Thing.id.in_(ids),
                    Thing.name_is_auto.is_(True),
                )
                # Read as written: a set-based write (a bulk edit) bypasses the session.
                .execution_options(populate_existing=True)
            )
        ).scalars()
    )
    if not things:
        return {}
    loaded = await state.load(db, workspace_id, [thing.id for thing in things], fresh=True)
    renamed: dict[UUID, str] = {}
    for thing in things:
        name = name_for(thing, loaded[thing.id])
        if thing.name_stale:
            thing.name_stale = False
        if name != thing.name:
            thing.name = name
            renamed[thing.id] = name
        if not touch and db.is_modified(thing):
            # Written as it is, so the column's ``onupdate`` leaves it alone.
            flag_modified(thing, "updated_at")
    await db.flush()
    return renamed


async def mark_class_stale(db: AsyncSession, workspace_id: UUID, class_ids: Iterable[UUID]) -> None:
    """Mark the auto-named Things carrying any of ``class_ids`` for renaming."""

    ids = list(class_ids)
    if not ids:
        return
    carrying = select(ThingClassLink.thing_id).where(
        ThingClassLink.workspace_id == workspace_id, ThingClassLink.class_id.in_(ids)
    )
    await db.execute(
        update(Thing)
        .where(
            Thing.workspace_id == workspace_id,
            Thing.name_is_auto.is_(True),
            Thing.id.in_(carrying),
        )
        .values(name_stale=True, updated_at=Thing.updated_at)
        .execution_options(synchronize_session=False)
    )


async def mark_stale(db: AsyncSession, workspace_id: UUID, thing_ids: Iterable[UUID]) -> None:
    """Mark these Things (the auto-named ones among them) for renaming."""

    ids = list(dict.fromkeys(thing_ids))
    for start in range(0, len(ids), 1000):
        await db.execute(
            update(Thing)
            .where(
                Thing.workspace_id == workspace_id,
                Thing.name_is_auto.is_(True),
                Thing.id.in_(ids[start : start + 1000]),
            )
            .values(name_stale=True, updated_at=Thing.updated_at)
            .execution_options(synchronize_session=False)
        )


async def refresh_stale(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Rename one batch of marked Things, one workspace per transaction;
    returns how many were handled (0: none waits)."""

    async with session_factory() as db:
        rows = list(
            await db.execute(
                select(Thing.workspace_id, Thing.id)
                .where(Thing.name_stale.is_(True))
                .order_by(Thing.workspace_id, Thing.id)
                .limit(BATCH)
            )
        )
    by_workspace: dict[UUID, list[UUID]] = {}
    for workspace_id, thing_id in rows:
        by_workspace.setdefault(workspace_id, []).append(thing_id)
    for workspace_id, ids in by_workspace.items():
        async with session_factory() as db, db.begin():
            await tree.lock_tree(db, workspace_id)
            await refresh(db, workspace_id, ids, touch=False)
            # A Thing named by hand meanwhile is left as it is.
            await db.execute(
                update(Thing)
                .where(Thing.workspace_id == workspace_id, Thing.id.in_(ids))
                .values(name_stale=False, updated_at=Thing.updated_at)
                .execution_options(synchronize_session=False)
            )
    return len(rows)
