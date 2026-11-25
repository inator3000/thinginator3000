"""One action over every Thing a search finds (``POST /things:bulk-search``),
all together.

The Things page picked "Select all 312": it sends the search as it shows it,
the Things it let go out of it (``exclude_ids``) and how many it said the
action changes (``count``). Under the workspace's tree lock the search is
found again, as the action is applied: another count than the page's (a
Thing added, moved, deleted meanwhile) changes nothing and answers 409
thing.bulk_count_changed with the count found now, for the page to ask
again. Then the whole set changes in one transaction, a few statements
whatever its size (``set_based``), so the tree lock is held well under a
second for thousands of Things. The rules are the single routes': a Thing
one of them refuses (thing.move_cycle, thing.has_children, …) fails the
whole action with that route's code and kind, its name before its message,
and nothing is changed. Files of the Things deleted leave the disk once the
transaction is committed, never before.
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.files.cleanup import remove_stored
from app.application.things import class_links, commands, queries, set_based, tree
from app.contracts.bulk import (
    BULK_SEARCH_MAX,
    BulkSearchOut,
    ThingSearchBulkIn,
    ThingSearchClassIn,
    ThingSearchDeleteIn,
    ThingSearchIn,
    ThingSearchMoveIn,
    ThingSearchStatusIn,
    ThingsInsideBySearchIn,
    ThingsInsideIn,
)
from app.contracts.things import ChildrenPolicy
from app.ports.files import FileStore
from app.ports.persistence import UnitOfWorkFactory
from db.models import Thing


async def count_inside(
    payload: ThingsInsideIn | ThingsInsideBySearchIn, workspace: OperationContext, db: AsyncSession
) -> int:
    """``POST /things:inside``: how many Things a status change with
    ``inside`` marks besides those it names, by their ids or by the search
    (less those let go, which stay as they are with what they hold, as the
    action leaves them). A search finding more than an action may change is
    refused as the action is."""

    if isinstance(payload, ThingsInsideIn):
        return await queries.inside_count(payload.ids, payload.status, workspace, db)
    workspace_id = workspace.workspace_id
    found = await _found(payload.search, payload.exclude_ids, workspace_id, db)
    if len(found) > BULK_SEARCH_MAX:
        raise errors.bulk_too_many(len(found), BULK_SEARCH_MAX)
    ids = [thing_id for thing_id, _name in found]
    # Only a question: read without locking a row, as the count by ids is.
    marked = await set_based.held(
        db, workspace_id, ids, payload.status.value, payload.exclude_ids, lock=False
    )
    return len(marked)


async def _found(
    search: ThingSearchIn, exclude_ids: list[UUID], workspace_id: UUID, db: AsyncSession
) -> list[tuple[UUID, str]]:
    statement, _ = await queries.searched(
        select(Thing.id, Thing.name),
        db,
        workspace_id,
        q=search.q,
        parent_id=search.parent_id,
        top_level=search.top_level,
        within=search.within,
        is_place=search.is_place,
        statuses=sorted({item.value for item in search.status or ()}),
        tag=search.tag,
        class_id=search.class_id,
        slotted=search.slotted,
    )
    if exclude_ids:
        statement = statement.where(Thing.id.not_in(exclude_ids))
    rows = (await db.execute(statement.order_by(Thing.name, Thing.id))).all()
    return [(row[0], row[1]) for row in rows]


async def _refuse_left_out_inside(
    left_out: list[UUID], found: list[tuple[UUID, str]], workspace_id: UUID, db: AsyncSession
) -> None:
    """A Thing let go that sits inside a found one: deleting the found one with
    all it holds would take it too, so the action is refused whole."""
    names = dict(found)
    walk = tree.ancestors_cte(workspace_id, left_out, name="left_out_ancestors")
    rows = (await db.execute(select(walk.c.start_id, walk.c.id).order_by(walk.c.start_id))).all()
    holder = next(((start, above) for start, above in rows if above in names), None)
    if holder is None:
        return
    left = await db.scalar(
        select(Thing.name).where(Thing.workspace_id == workspace_id, Thing.id == holder[0])
    )
    raise errors.bulk_left_out_inside(left or "A Thing", names[holder[1]])


async def run(
    payload: ThingSearchBulkIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
) -> BulkSearchOut:
    workspace_id = workspace.workspace_id

    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        # What all of them get is the request's: a parent or a class the
        # workspace does not have fails it whole, before any Thing is tried.
        parent = cls = None
        if isinstance(payload, ThingSearchMoveIn) and payload.parent_id is not None:
            parent = await commands.owned_parent(db, workspace_id, payload.parent_id)
        if isinstance(payload, ThingSearchClassIn):
            cls = await class_links.owned_class(db, workspace_id, payload.class_id)

        found = await _found(payload.search, payload.exclude_ids, workspace_id, db)
        if len(found) > BULK_SEARCH_MAX:
            raise errors.bulk_too_many(len(found), BULK_SEARCH_MAX)
        if len(found) != payload.count:
            raise errors.bulk_count_changed(len(found), payload.count)
        if (
            isinstance(payload, ThingSearchDeleteIn)
            and payload.children == ChildrenPolicy.DELETE_SUBTREE
            and payload.exclude_ids
        ):
            await _refuse_left_out_inside(payload.exclude_ids, found, workspace_id, db)

        ids = [thing_id for thing_id, _name in found]
        if isinstance(payload, ThingSearchMoveIn):
            changed = await set_based.move(db, workspace, ids, parent)
        elif isinstance(payload, ThingSearchStatusIn):
            changed = await set_based.set_status(
                db,
                workspace,
                ids,
                payload.status.value,
                inside=payload.inside,
                left_out=payload.exclude_ids,
            )
        elif isinstance(payload, ThingSearchClassIn):
            changed = await set_based.apply_class(db, workspace, ids, cls)
        else:
            assert isinstance(payload, ThingSearchDeleteIn)
            changed = await set_based.delete_things(db, workspace, ids, payload.children)
        if isinstance(changed, set_based.Refused):
            raise errors.bulk_failed(changed.name, changed.error)
        await uow.commit()

    await remove_stored(store, workspace_id, list(changed.removed_files))
    return BulkSearchOut(count=len(found), done=changed.done, unchanged=changed.unchanged)
