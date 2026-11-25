"""One action over many Things (``POST /things:bulk``), answered Thing by Thing.

Each Thing goes through the single route's own command, in its own
transaction: what one Thing breaks (a move into itself, a delete of one that
holds others without saying what happens to them) fails that Thing alone, and
what went before stays done. The rules are the single routes', checked again
for each Thing under the tree lock that command takes; the request's role is
checked once, as for any request. An unexpected failure (the database gone)
ends the request with what went before committed, as N single requests
would leave it.
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from inator_backend_kit.errors import ApplicationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.bulk import each, summed
from app.application.things import class_links, commands
from app.contracts.bulk import (
    BulkOut,
    BulkOutcome,
    ThingBulkClassIn,
    ThingBulkDeleteIn,
    ThingBulkIn,
    ThingBulkMoveIn,
    ThingBulkStatusIn,
)
from app.contracts.things import ThingMoveIn, ThingPatch
from app.ports.files import FileStore
from app.ports.persistence import UnitOfWorkFactory
from db.models import Thing


async def run(
    payload: ThingBulkIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
) -> BulkOut:
    if isinstance(payload, ThingBulkMoveIn):
        # Where they all go is the request's: one the workspace does not have
        # fails it whole (thing.parent_not_found), before any Thing is tried.
        if payload.parent_id is not None:
            await commands.owned_parent(db, workspace.workspace_id, payload.parent_id)
        move = ThingMoveIn(parent_id=payload.parent_id)

        async def one(thing_id: UUID) -> BulkOutcome:
            await commands.move_thing(
                thing_id=thing_id,
                payload=move,
                workspace=workspace,
                db=db,
                uow_factory=uow_factory,
                store=store,
            )
            return BulkOutcome.DONE

        return summed(await each(payload.ids, one))

    if isinstance(payload, ThingBulkStatusIn):
        patch = ThingPatch.model_validate(
            {"status": payload.status, "status_inside": payload.inside}
        )

        async def one(thing_id: UUID) -> BulkOutcome:
            await commands.update_thing(
                thing_id=thing_id,
                payload=patch,
                workspace=workspace,
                db=db,
                uow_factory=uow_factory,
            )
            return BulkOutcome.DONE

        return summed(await each(payload.ids, one))

    if isinstance(payload, ThingBulkClassIn):
        # The class is the request's, as the parent of a move: one the
        # workspace does not have fails it whole (class.not_found).
        await class_links.owned_class(db, workspace.workspace_id, payload.class_id)

        async def one(thing_id: UUID) -> BulkOutcome:
            applied = await class_links.apply_class_once(
                thing_id=thing_id,
                class_id=payload.class_id,
                workspace=workspace,
                db=db,
                uow_factory=uow_factory,
            )
            return BulkOutcome.DONE if applied else BulkOutcome.UNCHANGED

        return summed(await each(payload.ids, one))

    assert isinstance(payload, ThingBulkDeleteIn)
    # A Thing named here and inside another named before it, deleted with it
    # (``delete_subtree``), is gone when its turn comes: done, as asked. Only
    # one the workspace did not have to begin with is not found.
    there = set(
        (
            await db.execute(
                select(Thing.id).where(
                    Thing.workspace_id == workspace.workspace_id, Thing.id.in_(payload.ids)
                )
            )
        ).scalars()
    )

    async def one(thing_id: UUID) -> BulkOutcome:
        if thing_id not in there:
            raise errors.thing_not_found()
        try:
            await commands.delete_thing(
                thing_id=thing_id,
                children=payload.children,
                workspace=workspace,
                db=db,
                uow_factory=uow_factory,
                store=store,
            )
        except ApplicationError as error:
            if error.code == errors.THING_NOT_FOUND:
                return BulkOutcome.DONE
            raise
        return BulkOutcome.DONE

    return summed(await each(payload.ids, one))
