"""One action over every Thing a search finds (``POST /things:bulk-search``),
all together.

The Things page picked "Select all 312": it sends the search as it shows it,
the Things it let go out of it (``exclude_ids``) and how many it said the
action changes (``count``). Under the workspace's tree lock the search is
found again, as the action is applied: another count than the page's (a
Thing added, moved, deleted meanwhile) changes nothing and answers 409
thing.bulk_count_changed with the count found now, for the page to ask
again. Then each Thing goes through the single route's own command, as
``POST /things:bulk`` takes it, but in one transaction: a Thing the command
refuses (thing.move_cycle, thing.has_children, …) fails the whole action
with that route's code and kind, its name before its message, and nothing
is changed. Files of the Things deleted leave the disk once the transaction
is committed, never before.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from types import TracebackType
from typing import Self
from uuid import UUID

from inator_backend_kit.context import OperationContext
from inator_backend_kit.errors import ApplicationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.files.cleanup import remove_stored
from app.application.things import class_links, commands, queries, tree
from app.contracts.bulk import (
    BULK_SEARCH_MAX,
    BulkSearchOut,
    ThingSearchBulkIn,
    ThingSearchClassIn,
    ThingSearchDeleteIn,
    ThingSearchMoveIn,
    ThingSearchStatusIn,
)
from app.contracts.things import ChildrenPolicy, ThingMoveIn, ThingPatch
from app.ports.files import FileStore
from app.ports.persistence import UnitOfWorkFactory
from db.models import Thing


class _Step:
    """The unit of work a single route's command opens, inside the action's
    transaction: its commit writes what the command did and leaves the
    transaction open; a failure goes on up and the action's rolls it all back."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        await self._session.flush()


class _Steps:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def __call__(self) -> _Step:
        return _Step(self._session)


class _RemovedAfterCommit:
    """The file store, but a file a command removes is only noted: it leaves
    the disk once the action is committed (a rolled back action keeps it)."""

    def __init__(self, store: FileStore) -> None:
        self._store = store
        self.removed: list[UUID] = []

    def remove(self, workspace_id: UUID, file_id: UUID) -> None:
        del workspace_id
        self.removed.append(file_id)

    def __getattr__(self, name: str):
        return getattr(self._store, name)


async def _found(
    payload: ThingSearchBulkIn, workspace_id: UUID, db: AsyncSession
) -> list[tuple[UUID, str]]:
    search = payload.search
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
    if payload.exclude_ids:
        statement = statement.where(Thing.id.not_in(payload.exclude_ids))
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
    steps = _Steps(db)
    files = _RemovedAfterCommit(store)
    done = unchanged = 0

    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        # What all of them get is the request's: a parent or a class the
        # workspace does not have fails it whole, before any Thing is tried.
        if isinstance(payload, ThingSearchMoveIn) and payload.parent_id is not None:
            await commands.owned_parent(db, workspace_id, payload.parent_id)
        if isinstance(payload, ThingSearchClassIn):
            await class_links.owned_class(db, workspace_id, payload.class_id)

        found = await _found(payload, workspace_id, db)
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

        one = _action(payload, workspace, db, steps, files)
        for thing_id, name in found:
            try:
                applied = await one(thing_id)
            except ApplicationError as error:
                raise errors.bulk_failed(name, error) from None
            if applied:
                done += 1
            else:
                unchanged += 1
        await uow.commit()

    await remove_stored(store, workspace_id, files.removed)
    return BulkSearchOut(count=len(found), done=done, unchanged=unchanged)


def _action(
    payload: ThingSearchBulkIn,
    workspace: OperationContext,
    db: AsyncSession,
    steps: UnitOfWorkFactory,
    files: FileStore,
) -> Callable[[UUID], Awaitable[bool]]:
    """What is done to one Thing: True when it changed, False when it needed nothing."""

    if isinstance(payload, ThingSearchMoveIn):
        move = ThingMoveIn(parent_id=payload.parent_id)

        async def moved(thing_id: UUID) -> bool:
            await commands.move_thing(
                thing_id=thing_id,
                payload=move,
                workspace=workspace,
                db=db,
                uow_factory=steps,
                store=files,
            )
            return True

        return moved

    if isinstance(payload, ThingSearchStatusIn):
        patch = ThingPatch.model_validate({"status": payload.status})

        async def set_status(thing_id: UUID) -> bool:
            await commands.update_thing(
                thing_id=thing_id, payload=patch, workspace=workspace, db=db, uow_factory=steps
            )
            return True

        return set_status

    if isinstance(payload, ThingSearchClassIn):

        async def classed(thing_id: UUID) -> bool:
            return await class_links.apply_class_once(
                thing_id=thing_id,
                class_id=payload.class_id,
                workspace=workspace,
                db=db,
                uow_factory=steps,
            )

        return classed

    assert isinstance(payload, ThingSearchDeleteIn)

    async def deleted(thing_id: UUID) -> bool:
        # A Thing inside another found before it, deleted with it
        # (``delete_subtree``), is gone when its turn comes: done, as asked.
        try:
            await commands.delete_thing(
                thing_id=thing_id,
                children=payload.children,
                workspace=workspace,
                db=db,
                uow_factory=steps,
                store=files,
            )
        except ApplicationError as error:
            if error.code != errors.THING_NOT_FOUND:
                raise
        return True

    return deleted
