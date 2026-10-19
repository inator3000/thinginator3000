from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import ThingFile

PHOTO = "photo"
DOCUMENT = "document"


def thumbnail_url(thing_id: UUID, photo_id: UUID) -> str:
    return f"/api/things/{thing_id}/photos/{photo_id}/thumbnail"


def photo_out(photo: ThingFile, *, is_cover: bool) -> dict:
    return {
        "id": photo.id,
        "thing_id": photo.thing_id,
        "name": photo.name,
        "content_type": photo.content_type,
        "size_bytes": photo.size_bytes,
        "width": photo.width,
        "height": photo.height,
        "is_cover": is_cover,
        "thumbnail_url": thumbnail_url(photo.thing_id, photo.id),
        "original_url": f"/api/things/{photo.thing_id}/photos/{photo.id}/original",
        "created_at": photo.created_at,
    }


def document_out(document: ThingFile) -> dict:
    return {
        "id": document.id,
        "thing_id": document.thing_id,
        "name": document.name,
        "kind": document.kind,
        "content_type": document.content_type,
        "size_bytes": document.size_bytes,
        "download_url": f"/api/things/{document.thing_id}/documents/{document.id}/file",
        "created_at": document.created_at,
    }


def photo_list(photos: list[ThingFile], limit: int) -> dict:
    return {
        "items": [photo_out(photo, is_cover=index == 0) for index, photo in enumerate(photos)],
        "limit": limit,
    }


def ref(file: ThingFile | None) -> dict | None:
    if file is None:
        return None
    return {"id": file.id, "name": file.name}


def photo_order(statement):
    return statement.order_by(ThingFile.position, ThingFile.id)


async def covers(db: AsyncSession, workspace_id: UUID, thing_ids: list[UUID]) -> dict[UUID, dict]:
    """The cover (first photo) of each of ``thing_ids`` that has photos."""

    if not thing_ids:
        return {}
    ranked = (
        select(
            ThingFile.id,
            ThingFile.thing_id,
            ThingFile.width,
            ThingFile.height,
            func.row_number()
            .over(partition_by=ThingFile.thing_id, order_by=(ThingFile.position, ThingFile.id))
            .label("rank"),
        )
        .where(
            ThingFile.workspace_id == workspace_id,
            ThingFile.role == PHOTO,
            ThingFile.thing_id.in_(thing_ids),
        )
        .subquery()
    )
    rows = await db.execute(select(ranked).where(ranked.c.rank == 1))
    return {
        row.thing_id: {
            "id": row.id,
            "thumbnail_url": thumbnail_url(row.thing_id, row.id),
            "width": row.width,
            "height": row.height,
        }
        for row in rows
    }


async def file_counts(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> dict[str, int]:
    rows = await db.execute(
        select(ThingFile.role, func.count())
        .where(ThingFile.workspace_id == workspace_id, ThingFile.thing_id == thing_id)
        .group_by(ThingFile.role)
    )
    counts = {role: count for role, count in rows}
    return {"photos_count": counts.get(PHOTO, 0), "documents_count": counts.get(DOCUMENT, 0)}
