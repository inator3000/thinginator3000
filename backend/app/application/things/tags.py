"""A workspace's tags, created on first use whatever the case of their name."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Tag, name_key


async def tag_ids_for(db: AsyncSession, workspace_id: UUID, names: list[str]) -> list[UUID]:
    """The workspace's tag for each name, created on first use."""

    ids = []
    for name in names:
        key = name_key(name)
        existing = select(Tag.id).where(Tag.workspace_id == workspace_id, Tag.name_key == key)
        tag_id = (await db.execute(existing)).scalar_one_or_none()
        if tag_id is None:
            try:
                async with db.begin_nested():
                    tag = Tag(workspace_id=workspace_id, name=name)
                    db.add(tag)
                    await db.flush()
                    tag_id = tag.id
            except IntegrityError:
                # Another request created it first.
                tag_id = (await db.execute(existing)).scalar_one()
        ids.append(tag_id)
    return ids
