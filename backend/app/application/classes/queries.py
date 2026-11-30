from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.classes import follow, lineage, state
from app.application.things import class_links, slot_queries
from app.contracts import name_templates
from db.models import ThingClass, ThingClassLink


async def things_counts(
    db: AsyncSession, workspace_id: UUID, class_ids: list[UUID]
) -> dict[UUID, int]:
    counts = dict.fromkeys(class_ids, 0)
    if class_ids:
        counts.update(
            dict(
                (
                    await db.execute(
                        select(ThingClassLink.class_id, func.count())
                        .where(
                            ThingClassLink.workspace_id == workspace_id,
                            ThingClassLink.class_id.in_(class_ids),
                        )
                        .group_by(ThingClassLink.class_id)
                    )
                ).all()
            )
        )
    return counts


async def present(db: AsyncSession, workspace_id: UUID, classes: list[ThingClass]) -> list[dict]:
    tree = await lineage.parents(db, workspace_id)
    chains = {cls.id: lineage.ancestors(tree, cls.id)[::-1] for cls in classes}
    known = {cls.id: cls for cls in classes}
    known.update(
        await state.classes_by_id(
            db,
            workspace_id,
            {i for chain in chains.values() for i in chain} - set(known),
        )
    )
    above = {cls.id: [known[i] for i in chains[cls.id] if i in known] for cls in classes}
    field_ids = [item.id for cls in classes for item in cls.fields]
    field_ids += [item.id for chain in above.values() for one in chain for item in one.fields]
    usage = await slot_queries.field_usage(db, workspace_id, field_ids)
    counts = await things_counts(db, workspace_id, [cls.id for cls in classes])
    every = [*classes, *{one.id: one for chain in above.values() for one in chain}.values()]
    accepts_ids = {i for cls in every for item in cls.fields for i in item.accepts_class_ids}
    names = {cls.id: cls for cls in classes}
    names.update(
        await state.classes_by_id(db, workspace_id, [i for i in accepts_ids if i not in names])
    )

    sources = await follow.source_names(
        db,
        workspace_id,
        {item.follows_field_id for cls in every for item in cls.fields} - {None},
    )

    def follows_out(item) -> dict | None:
        if item.follows_column is not None:
            name = follow.source_name_of_column(item.follows_column)
            return {"field_id": None, "column": item.follows_column, "name": name}
        if item.follows_field_id is not None and sources.get(item.follows_field_id):
            return {
                "field_id": item.follows_field_id,
                "column": None,
                "name": sources[item.follows_field_id],
            }
        return None

    def field_out(item) -> dict:
        values_count, slotted_count = usage[item.id]
        accepts = [names[i] for i in item.accepts_class_ids if i in names]
        return {
            "id": item.id,
            "name": item.name,
            "type": item.field_type,
            "unit": item.unit,
            "required": item.required,
            "min": item.min_count,
            "max": item.max_count,
            "accepts_classes": [{"id": cls.id, "name": cls.name} for cls in accepts],
            "options": item.options or [],
            "default": item.default_value,
            "follows": follows_out(item),
            "values_count": values_count,
            "slotted_count": slotted_count,
        }

    def ref(cls: ThingClass | None) -> dict | None:
        return None if cls is None else {"id": cls.id, "name": cls.name}

    return [
        {
            "id": cls.id,
            "name": cls.name,
            "description": cls.description,
            "parent": ref(known.get(cls.parent_id)) if cls.parent_id else None,
            "inherited_fields": [
                {**field_out(item), "from_class": ref(one)}
                for one in above[cls.id]
                for item in one.fields
            ],
            "name_template": cls.name_template,
            "name_template_unknown": name_templates.unknown_tokens(
                cls.name_template or "",
                name_templates.field_names(
                    [*(item for one in above[cls.id] for item in one.fields), *cls.fields]
                ),
            ),
            "counted": cls.counted,
            "counted_inherited": any(one.counted for one in above[cls.id]),
            "fields": [field_out(item) for item in cls.fields],
            "things_count": counts[cls.id],
            "created_at": cls.created_at,
            "updated_at": cls.updated_at,
        }
        for cls in classes
    ]


async def list_classes(workspace: OperationContext, db: AsyncSession) -> dict:
    workspace_id = workspace.workspace_id
    classes = list(
        (
            await db.execute(
                select(ThingClass)
                .options(selectinload(ThingClass.fields))
                .where(ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None))
                .order_by(ThingClass.name_key, ThingClass.id)
            )
        ).scalars()
    )
    return {"items": await present(db, workspace_id, classes)}


async def get_class(class_id: UUID, workspace: OperationContext, db: AsyncSession) -> dict:
    cls = await class_links.owned_class(db, workspace.workspace_id, class_id)
    (out,) = await present(db, workspace.workspace_id, [cls])
    return out
