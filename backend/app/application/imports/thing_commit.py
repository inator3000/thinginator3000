"""One imported Thing, written in its own transaction.

``add_thing`` adds the Thing with its tags (the run's first, then its own),
the rows of its staged files and its history: ``created`` and one
``maintenance`` event per Homebox maintenance entry, on that entry's day.
The reads the run decides by sit here too: whether an entity was imported
already, whether an asset id is taken, the imported Thing an entity goes
into and the next free asset id.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.files.presenters import PHOTO
from app.application.imports import homebox
from app.application.imports.file_staging import StagedFile
from app.application.imports.run_state import ImportJob, RunProgress
from app.application.things import builtin, presenters
from app.application.things.history import event
from app.application.things.tags import tag_ids_for
from app.contracts.asset_ids import MAX_ASSET_ID
from app.contracts.things import TAGS_MAX
from db.models import Tag, Thing, ThingFile, ThingMaintenance, ThingTag, name_key, utc_now


async def imported_id(db: AsyncSession, workspace_id: UUID, ref: str) -> UUID | None:
    return (
        await db.execute(
            select(Thing.id).where(Thing.workspace_id == workspace_id, Thing.import_ref == ref)
        )
    ).scalar_one_or_none()


async def asset_taken(db: AsyncSession, workspace_id: UUID, asset_id: int) -> bool:
    holder = await db.execute(
        select(Thing.id).where(Thing.workspace_id == workspace_id, Thing.asset_id == asset_id)
    )
    return holder.first() is not None


async def imported_parent_id(
    db: AsyncSession,
    workspace_id: UUID,
    entities: Mapping[str, homebox.Entity],
    entity: homebox.Entity,
) -> UUID | None:
    """The imported Thing of the entity's parent; when that one was not
    imported (skipped, or deleted meanwhile), the nearest one above it."""

    parent_ref = entity.parent_ref
    seen: set[str] = set()
    while parent_ref is not None and parent_ref not in seen:
        seen.add(parent_ref)
        parent = entities.get(parent_ref)
        if parent is None:
            return None
        found = await imported_id(db, workspace_id, parent.import_ref)
        if found is not None:
            return found
        parent_ref = parent.parent_ref
    return None


async def destination_id(db: AsyncSession, job: ImportJob, progress: RunProgress) -> UUID | None:
    """Where the import's top-level Things go, while that Thing still exists."""

    if job.destination_id is None:
        return None
    found = await db.scalar(
        select(Thing.id).where(
            Thing.workspace_id == job.workspace_id, Thing.id == job.destination_id
        )
    )
    warned = any(item["code"] == "destination_gone" for item in progress.result["warnings"])
    if found is None and not warned:
        progress.warn(
            "destination_gone",
            "The chosen destination was deleted: the rest goes to the top level",
        )
    return found


async def next_asset_id(db: AsyncSession, workspace_id: UUID, reserved_above: int) -> int | None:
    """The next free number above the workspace's highest and above
    ``reserved_above`` (the export's own); none past ``MAX_ASSET_ID``."""

    highest = (
        await db.execute(select(func.max(Thing.asset_id)).where(Thing.workspace_id == workspace_id))
    ).scalar_one()
    following = max(highest or 0, reserved_above) + 1
    return following if following <= MAX_ASSET_ID else None


async def add_thing(
    db: AsyncSession,
    job: ImportJob,
    entity: homebox.Entity,
    asset_id: int | None,
    parent_id: UUID | None,
    stored: list[StagedFile],
    progress: RunProgress,
) -> None:
    """Add the Thing, its tags, files and history, and count it in the result."""

    workspace_id = job.workspace_id
    created_at = entity.created_at or utc_now()
    thing = Thing(
        workspace_id=workspace_id,
        parent_id=parent_id,
        asset_id=asset_id,
        import_ref=entity.import_ref,
        name=entity.name,
        notes=entity.notes,
        is_place=entity.is_place,
        status=entity.status,
        quantity=entity.quantity,
        manufacturer=entity.manufacturer,
        model=entity.model,
        serial_number=entity.serial_number,
        purchased_at=entity.purchased_at,
        price=entity.price,
        currency=job.currency if entity.price is not None else None,
        vendor=entity.vendor,
        warranty_until=entity.warranty_until,
        created_at=created_at,
    )
    # The defaults of a Thing made here: a place shows Purchase & warranty
    # only with something recorded in it.
    for flag, shown in builtin.shown_on_create(
        entity.is_place, builtin.PURCHASE.values(thing)
    ).items():
        setattr(thing, flag, shown)
    db.add(thing)
    await db.flush()

    tags = await add_tags(db, job, entity, thing, progress)
    photos, documents = add_files(db, workspace_id, thing, stored)
    await _add_history(db, job, entity, thing, tags, photos, documents, created_at)

    result = progress.result
    result["places" if entity.is_place else "things"] += 1
    result["photos"] += photos
    result["documents"] += documents
    result["maintenance"] += len(entity.maintenance)
    result["stored_bytes"] += sum(item.stored_bytes for item in stored)


async def add_tags(
    db: AsyncSession, job: ImportJob, entity: homebox.Entity, thing: Thing, progress: RunProgress
) -> list[str]:
    """Link the run's tags, then the Thing's own; the names linked."""

    workspace_id = job.workspace_id
    tags, left_out = _merged_tags(job.tags, entity.tags)
    if left_out:
        progress.warn(
            "tags_left_out",
            f"{entity.name}: {left_out} of its own tags left out"
            f" — a thing holds at most {TAGS_MAX} with the import's tags",
        )
    if tags:
        known = set(
            (
                await db.execute(
                    select(Tag.name_key).where(
                        Tag.workspace_id == workspace_id,
                        Tag.name_key.in_([name_key(tag) for tag in tags]),
                    )
                )
            ).scalars()
        )
        progress.result["tags_created"] += sum(1 for tag in tags if name_key(tag) not in known)
        tag_ids = await tag_ids_for(db, workspace_id, tags)
        await db.execute(
            insert(ThingTag),
            [
                {"workspace_id": workspace_id, "thing_id": thing.id, "tag_id": tag_id}
                for tag_id in dict.fromkeys(tag_ids)
            ],
        )
    return tags


def add_files(
    db: AsyncSession, workspace_id: UUID, thing: Thing, stored: list[StagedFile]
) -> tuple[int, int]:
    """The staged files' rows, photos in their order; how many photos and documents."""

    photo_position = 0
    for item in stored:
        db.add(
            ThingFile(
                id=item.id,
                workspace_id=workspace_id,
                thing_id=thing.id,
                role=item.role,
                name=item.name,
                content_type=item.content_type,
                size_bytes=item.size_bytes,
                sha256=item.sha256,
                width=item.width,
                height=item.height,
                kind=item.kind,
                position=photo_position if item.role == PHOTO else 0,
            )
        )
        if item.role == PHOTO:
            photo_position += 1
    photos = sum(1 for item in stored if item.role == PHOTO)
    documents = len(stored) - photos
    return photos, documents


def add_maintenance(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    entries: list[homebox.Maintenance],
    currency: str | None,
) -> None:
    """The Thing's maintenance entries; a cost naming no currency is in ``currency``."""

    for entry in entries:
        db.add(
            ThingMaintenance(
                workspace_id=workspace_id,
                thing_id=thing.id,
                title=entry.title,
                notes=entry.notes,
                cost=entry.cost,
                currency=(entry.currency or currency) if entry.cost is not None else None,
                scheduled_on=entry.scheduled_on,
                done_on=entry.done_on,
                created_at=entry.created_at,
            )
        )


async def _add_history(
    db: AsyncSession,
    job: ImportJob,
    entity: homebox.Entity,
    thing: Thing,
    tags: list[str],
    photos: int,
    documents: int,
    created_at: datetime,
) -> None:
    """The ``created`` event and one ``maintenance`` event per entry."""

    workspace_id = thing.workspace_id
    parent = await db.get(Thing, thing.parent_id) if thing.parent_id is not None else None
    created = event(
        workspace_id,
        thing.id,
        "created",
        {
            "name": thing.name,
            "asset_id": thing.asset_id,
            "status": thing.status,
            "parent": presenters.ref(parent),
            "tags": tags,
            "source": homebox.SOURCE,
            "photos": photos,
            "documents": documents,
        },
    )
    created.created_at = created_at
    db.add(created)
    for entry in entity.maintenance:
        db.add(_maintenance_event(workspace_id, thing.id, entry, created_at, job.currency))


def _merged_tags(run_tags: list[str], own: list[str]) -> tuple[list[str], int]:
    """The run's tags, then the Thing's own: one per name whatever its case
    (the first spelling), at most a Thing's ``TAGS_MAX``; and how many of its
    own did not fit."""

    merged: dict[str, str] = {}
    for tag in [*run_tags, *own]:
        merged.setdefault(name_key(tag), tag)
    kept = list(merged.values())[:TAGS_MAX]
    kept_keys = {name_key(tag) for tag in kept}
    left_out = len({name_key(tag) for tag in own} - kept_keys)
    return kept, left_out


def _maintenance_event(
    workspace_id: UUID,
    thing_id: UUID,
    entry: homebox.Maintenance,
    fallback: datetime,
    currency: str,
):
    payload: dict[str, Any] = {
        "name": entry.title,
        "description": entry.notes,
        "cost": entry.cost,
        "currency": currency if entry.cost is not None else None,
        "date": entry.day,
        "scheduled": entry.done_on is None and entry.scheduled_on is not None,
        "source": homebox.SOURCE,
    }
    row = event(workspace_id, thing_id, "maintenance", payload)
    # On its own day in the history (noon UTC, the same day everywhere near it).
    row.created_at = datetime.combine(entry.day, time(12), UTC) if entry.day else fallback
    return row
