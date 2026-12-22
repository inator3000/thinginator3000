"""Moving some of a Thing's quantity: the move splits it in two.

The new Thing is the moved part. It takes what a duplicate takes (every
column but its own, its tags, classes, their values and its slot limits)
under the same name, with its own quantity, the next free asset id and the
place and slot the move names; the serial number comes along like every
other field, and so do the purchases of the pieces moved: what both cost is
what the source did. Like a duplicate it gets copies of the photos (in their order,
the same cover) and, unlike one, of the documents too: it is the same thing,
bought together. Each copy is a file of its own (``file_copies``), so deleting
either Thing later leaves the other's files. Maintenance, what is inside the Thing and its
history stay with the source. The source keeps its id, place, slot and
the rest of the quantity, so the total is what it was.

History: ``split_into`` on the source and ``split_from`` on the new Thing,
each naming the other, and ``slot_filled`` on the parent when a slot is filled.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.things import asset_ids, presenters, purchases
from app.application.things.duplicate import copied_columns, copy_rows
from app.application.things.file_copies import FileCopies, copy_files
from app.application.things.history import event
from db.models import ClassField, Thing, ThingClass, utc_now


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
    the files were stored before the lock (``FileCopies.stage``), their rows
    go with the caller's COMMIT."""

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
    await copy_files(db, workspace_id, source.id, moved.id, copies)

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
    # What the moved pieces cost goes with them, and each one's fields that
    # follow the quantity or the price read its own.
    await purchases.share(db, source, moved, count)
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
