"""What an uploaded export would add to a workspace, and an import as the API shows it."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.imports.homebox import HomeboxExport
from app.application.things.tags import with_ancestors
from db.models import Tag, Thing, ThingImport, name_key

_CHUNK = 500

EMPTY_RESULT = {
    "places": 0,
    "things": 0,
    "photos": 0,
    "documents": 0,
    "maintenance": 0,
    "history": 0,
    "classes_created": 0,
    "classes_matched": 0,
    "lists_created": 0,
    "lists_matched": 0,
    "rules_created": 0,
    "rules_matched": 0,
    "tags_created": 0,
    "already_imported": 0,
    "renumbered": 0,
    "skipped_conflicts": 0,
    "files_skipped": 0,
    "stored_bytes": 0,
    "warnings": [],
}


def _chunks(values: list, size: int = _CHUNK) -> Iterable[list]:
    for start in range(0, len(values), size):
        yield values[start : start + size]


async def imported_refs(db: AsyncSession, workspace_id: UUID, refs: list[str]) -> set[str]:
    """Which of ``refs`` Things of the workspace already carry."""

    found: set[str] = set()
    for chunk in _chunks(refs):
        rows = await db.execute(
            select(Thing.import_ref).where(
                Thing.workspace_id == workspace_id, Thing.import_ref.in_(chunk)
            )
        )
        found.update(rows.scalars())
    return found


async def _taken_names(
    db: AsyncSession, workspace_id: UUID, asset_ids: list[int]
) -> dict[int, str]:
    """The name keys of the workspace's Things holding these asset ids."""

    names: dict[int, str] = {}
    for chunk in _chunks(asset_ids):
        rows = await db.execute(
            select(Thing.asset_id, Thing.name).where(
                Thing.workspace_id == workspace_id, Thing.asset_id.in_(chunk)
            )
        )
        names.update((asset_id, name_key(name)) for asset_id, name in rows.tuples())
    return names


async def measure(db: AsyncSession, workspace_id: UUID, export: HomeboxExport) -> dict:
    """The preview: what an import would add, against the workspace as it is now."""

    already = await imported_refs(db, workspace_id, [e.import_ref for e in export.entities])
    pending = [entity for entity in export.entities if entity.import_ref not in already]

    wanted_ids = sorted({entity.asset_id for entity in pending if entity.asset_id is not None})
    taken = await _taken_names(db, workspace_id, wanted_ids)

    # The Things' tags and every tag above one of them, which the import makes too.
    carried = [tag for entity in pending for tag in entity.tags]
    above = [spec.name for spec in with_ancestors(carried, export.tag_tree)]
    tag_keys = sorted({name_key(tag) for tag in [*carried, *above]})
    existing_tags: set[str] = set()
    for chunk in _chunks(tag_keys):
        rows = await db.execute(
            select(Tag.name_key).where(Tag.workspace_id == workspace_id, Tag.name_key.in_(chunk))
        )
        existing_tags.update(rows.scalars())

    return {
        "counts": {
            "places": sum(1 for entity in pending if entity.is_place),
            "things": sum(1 for entity in pending if not entity.is_place),
            "photos": sum(len(entity.photos) for entity in pending),
            "documents": sum(len(entity.documents) for entity in pending),
            "tags": len(tag_keys),
            "maintenance": sum(len(entity.maintenance) for entity in pending),
            "history": sum(len(getattr(entity, "events", ())) for entity in pending),
            # A Thinginator export of a whole workspace (version 2) only.
            "lists": len(getattr(export, "lists", ())),
        },
        "new_tags": len(set(tag_keys) - existing_tags),
        "already_imported": len(export.entities) - len(pending),
        "asset_id_conflicts": sum(1 for entity in pending if entity.asset_id in taken),
        # Of those, the ones a Thing of the same name holds: an asset id is a
        # number every workspace and Homebox hand out from 1, so a taken one
        # alone says nothing; with the name too it is most likely the same
        # thing (an export of what is here brought back).
        "known_things": sum(
            1
            for entity in pending
            if entity.asset_id in taken and taken[entity.asset_id] == name_key(entity.name)
        ),
        "custom_fields": export.custom_fields,
        "skipped_thumbnails": export.skipped_thumbnails,
        "exported_at": export.exported_at,
        "warnings": [warning.as_dict() for warning in export.warnings],
    }


def effective_status(job: ThingImport) -> str:
    """The stored status, except that a queued or running import nobody
    holds or will pick up again (its last lease ran out) has failed."""

    if job.status in {"queued", "running"} and job.available_at is None:
        return "failed"
    return job.status


def is_active(job: ThingImport) -> bool:
    return effective_status(job) in {"queued", "running"}


def import_out(job: ThingImport) -> dict:
    status = effective_status(job)
    return {
        "id": job.id,
        "source": job.source,
        "status": status,
        "file_name": job.file_name,
        "size_bytes": job.size_bytes,
        "conflict_policy": job.conflict_policy,
        "currency": job.currency,
        "tags": job.tags or [],
        "destination_id": job.destination_id,
        "preview": job.preview,
        "result": {**EMPTY_RESULT, **(job.result or {})},
        "done": job.done,
        "total": job.total,
        "error": (job.last_error or "The import stopped") if status == "failed" else None,
        "created_at": job.created_at,
        "finished_at": job.finished_at,
    }
