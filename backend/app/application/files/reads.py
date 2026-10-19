"""Reads of a Thing's files shared by the commands and the queries."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import file_not_found
from app.application.files.presenters import PHOTO, photo_order
from db.models import ThingFile


async def count_files(db: AsyncSession, workspace_id: UUID, thing_id: UUID, role: str) -> int:
    return (
        await db.execute(
            select(func.count()).where(
                ThingFile.workspace_id == workspace_id,
                ThingFile.thing_id == thing_id,
                ThingFile.role == role,
            )
        )
    ).scalar_one()


async def photos_of(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> list[ThingFile]:
    """The Thing's photos in their order; the first is the cover."""

    return list(
        (
            await db.execute(
                photo_order(
                    select(ThingFile).where(
                        ThingFile.workspace_id == workspace_id,
                        ThingFile.thing_id == thing_id,
                        ThingFile.role == PHOTO,
                    )
                )
            )
        )
        .scalars()
        .all()
    )


async def owned_file(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, file_id: UUID, role: str
) -> ThingFile:
    """A file of this Thing, in this workspace and of this role; anything else is a 404."""

    file = (
        await db.execute(
            select(ThingFile).where(
                ThingFile.id == file_id,
                ThingFile.workspace_id == workspace_id,
                ThingFile.thing_id == thing_id,
                ThingFile.role == role,
            )
        )
    ).scalar_one_or_none()
    if file is None:
        raise file_not_found()
    return file
