"""A workspace's default classes: the classes every new Thing (not a place) gets.

Set in Settings → Workspace → General (``PUT /workspaces/{id}/default-classes``,
its owners and editors), read in ``/settings``' ``default_classes``, applied by
``create_thing`` when a request names no ``class_ids``; the Add form starts
with them picked, so whoever adds a Thing sees them and may drop one. A class
deleted leaves the list with it.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from db.models import ThingClass, WorkspaceDefaultClass


async def default_classes(db: AsyncSession, workspace_id: UUID) -> list[ThingClass]:
    return list(
        (
            await db.execute(
                select(ThingClass)
                .join(WorkspaceDefaultClass, WorkspaceDefaultClass.class_id == ThingClass.id)
                .where(WorkspaceDefaultClass.workspace_id == workspace_id)
                .order_by(WorkspaceDefaultClass.position)
            )
        ).scalars()
    )


async def default_class_ids(db: AsyncSession, workspace_id: UUID) -> list[UUID]:
    return [cls.id for cls in await default_classes(db, workspace_id)]


async def set_default_classes(db: AsyncSession, workspace_id: UUID, class_ids: list[UUID]) -> None:
    """Make ``class_ids`` (custom classes of the workspace, in order) its default classes."""

    wanted = list(dict.fromkeys(class_ids))
    if wanted:
        found = set(
            (
                await db.execute(
                    select(ThingClass.id).where(
                        ThingClass.workspace_id == workspace_id,
                        ThingClass.builtin_key.is_(None),
                        ThingClass.id.in_(wanted),
                    )
                )
            ).scalars()
        )
        if found != set(wanted):
            raise errors.default_class_not_found()
    await db.execute(
        delete(WorkspaceDefaultClass).where(WorkspaceDefaultClass.workspace_id == workspace_id)
    )
    for position, class_id in enumerate(wanted):
        db.add(
            WorkspaceDefaultClass(workspace_id=workspace_id, class_id=class_id, position=position)
        )
    await db.flush()
