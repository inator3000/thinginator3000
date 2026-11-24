"""Moving some of a Thing's quantity: the move splits it in two.

The new Thing is the moved part. It takes what a duplicate takes (every
column but its own, its tags, classes, their values and its slot limits)
under the same name, with its own quantity, the next free asset id and the
place and slot the move names; the serial number comes along like every
other field. Unlike a duplicate it also gets copies of the photos (in their
order, the same cover) and documents: it is the same thing, and a list
without its picture would not say so. Each copy is a file of its own
(``FileStore.copy``: a hard link on disk), so deleting either Thing later
leaves the other's files. Maintenance, what is inside the Thing and its
history stay with the source. The source keeps its id, place, slot and
the rest of the quantity, so the total is what it was.

History: ``split_into`` on the source and ``split_from`` on the new Thing,
each naming the other, and ``slot_filled`` on the parent when a slot is filled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

import anyio
from inator_backend_kit import uuid7
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.things import asset_ids, presenters
from app.application.things.duplicate import copied_columns, copy_rows
from app.application.things.history import event
from app.ports.files import FileStore
from db.models import ClassField, Thing, ThingClass, ThingFile, utc_now


@dataclass
class FileCopies:
    """The files a split stored for its new Thing: removed again when its
    transaction is known not to have committed."""

    store: FileStore
    workspace_id: UUID
    ids: list[UUID] = field(default_factory=list)

    def remove(self) -> None:
        for file_id in self.ids:
            self.store.remove(self.workspace_id, file_id)


async def split_off(
    db: AsyncSession,
    workspace_id: UUID,
    source: Thing,
    count: int,
    *,
    new_id: UUID,
    parent: Thing | None,
    slot: tuple[ThingClass, ClassField] | None,
    copies: FileCopies,
) -> Thing:
    """``count`` of ``source`` (fewer than it has) as a new Thing in
    ``parent`` (and ``slot``). Runs under the tree lock with ``source`` locked;
    the files are stored before the caller's COMMIT, their rows with it."""

    moved = Thing(
        id=new_id,
        workspace_id=workspace_id,
        parent_id=parent.id if parent is not None else None,
        slot_field_id=slot[1].id if slot is not None else None,
        asset_id=await asset_ids.next_free(db, workspace_id),
        name=source.name,
        **{**copied_columns(source), "quantity": count},
    )
    db.add(moved)
    await db.flush()
    await copy_rows(db, workspace_id, source.id, moved.id)
    await _copy_files(db, workspace_id, source.id, moved.id, copies)

    before = source.quantity
    source.quantity = before - count
    source.updated_at = utc_now()
    tags = [tag.name for tag in source.tags]
    into = {
        "count": count,
        "thing": presenters.ref(moved),
        "asset_id": moved.asset_id,
        "to": presenters.ref(parent),
        "quantity": {"from": before, "to": source.quantity},
    }
    came = {
        "count": count,
        "thing": presenters.ref(source),
        "from_asset_id": source.asset_id,
        "name": moved.name,
        "asset_id": moved.asset_id,
        "status": moved.status,
        "parent": presenters.ref(parent),
        "tags": tags,
    }
    if slot is not None:
        into["slot"] = came["slot"] = presenters.field_ref(*slot)
    db.add(event(workspace_id, source.id, "split_into", into))
    db.add(event(workspace_id, moved.id, "split_from", came))
    if slot is not None:
        db.add(
            event(
                workspace_id,
                parent.id,
                "slot_filled",
                {"field": presenters.field_ref(*slot), "child": presenters.ref(moved)},
            )
        )
    await db.flush()
    return moved


async def _copy_files(
    db: AsyncSession, workspace_id: UUID, source_id: UUID, target_id: UUID, copies: FileCopies
) -> None:
    rows = list(
        (
            await db.execute(
                select(ThingFile)
                .where(ThingFile.workspace_id == workspace_id, ThingFile.thing_id == source_id)
                .order_by(ThingFile.role, ThingFile.position, ThingFile.id)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return
    planned = [(row, uuid7()) for row in rows]

    def store_all() -> list[UUID]:
        copies.store.check_free_space()
        stored = []
        for row, file_id in planned:
            # Listed before the copy: a failure part way through removes it too.
            copies.ids.append(file_id)
            if copies.store.copy(workspace_id, row.id, file_id):
                stored.append(file_id)
        return stored

    # Links are quick; shielded, so a cancelled request cannot leave a copy
    # behind that the cleanup did not know of yet.
    with anyio.CancelScope(shield=True):
        stored = set(await anyio.to_thread.run_sync(store_all))
    db.add_all(
        ThingFile(
            id=file_id,
            workspace_id=workspace_id,
            thing_id=target_id,
            role=row.role,
            name=row.name,
            content_type=row.content_type,
            size_bytes=row.size_bytes,
            sha256=row.sha256,
            width=row.width,
            height=row.height,
            kind=row.kind,
            position=row.position,
        )
        for row, file_id in planned
        if file_id in stored
    )
