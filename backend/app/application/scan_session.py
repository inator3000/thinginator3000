"""Scan several, kept on the server: the Things a member gathers on the Scan
page, one session per member and workspace, on all of their devices.

A Thing joins once, newest first; scanning it again keeps its place. Remove
takes one out, an action done on the selection takes out the Things it was
done to (what was scanned meanwhile stays), Clear ends the session. Each
change keeps it 24 hours from then; after that it is over, and the next scan
starts a new one. Every change takes the session's row lock first, so two
devices adding at once each see the other's Thing.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.things import presenters
from app.application.things.queries import get_owned_thing
from app.contracts.bulk import BULK_MAX
from app.contracts.scan import (
    ScanSessionAddOut,
    ScanSessionItemIn,
    ScanSessionOut,
    ScanSessionRemoveIn,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import ScanSession, ScanSessionItem, Thing, utc_now

# A session left alone this long is over.
IDLE = timedelta(hours=24)
# As many as one action of the selection bar takes.
MAX_ITEMS = BULK_MAX


def now() -> datetime:
    """The time a session's changes are stamped and its idle limit measured by."""

    return utc_now()


def _expires(session: ScanSession) -> datetime:
    changed = session.updated_at
    if changed.tzinfo is None:
        changed = changed.replace(tzinfo=UTC)
    return changed + IDLE


def _live(session: ScanSession | None) -> bool:
    return session is not None and now() < _expires(session)


def _mine(workspace: OperationContext):
    return (ScanSession.workspace_id == workspace.workspace_id) & (
        ScanSession.user_id == workspace.actor_id
    )


def _my_items(workspace: OperationContext):
    return (ScanSessionItem.workspace_id == workspace.workspace_id) & (
        ScanSessionItem.user_id == workspace.actor_id
    )


async def _session(
    db: AsyncSession, workspace: OperationContext, *, lock: bool
) -> ScanSession | None:
    statement = select(ScanSession).where(_mine(workspace))
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return (await db.execute(statement)).scalar_one_or_none()


async def _started(db: AsyncSession, workspace: OperationContext) -> ScanSession:
    """The member's session, locked; a new one when there is none or it is over.

    One that another device is ending just now is waited for and then made
    anew: an upsert that writes nothing new locks the row that is there, or
    inserts it, and never leaves without one."""

    insert = postgresql_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    await db.execute(
        insert(ScanSession)
        .values(
            workspace_id=workspace.workspace_id,
            user_id=workspace.actor_id,
            added=0,
            updated_at=now(),
        )
        .on_conflict_do_update(
            index_elements=["workspace_id", "user_id"], set_={"added": ScanSession.added}
        )
    )
    session = await _session(db, workspace, lock=True)
    assert session is not None
    if not _live(session):
        await db.execute(delete(ScanSessionItem).where(_my_items(workspace)))
        session.added = 0
    return session


async def _end(db: AsyncSession, workspace: OperationContext) -> None:
    await db.execute(delete(ScanSessionItem).where(_my_items(workspace)))
    await db.execute(delete(ScanSession).where(_mine(workspace)))


async def _held(db: AsyncSession, workspace: OperationContext) -> int:
    return (
        await db.execute(
            select(func.count()).select_from(ScanSessionItem).where(_my_items(workspace))
        )
    ).scalar_one()


async def _out(
    db: AsyncSession, workspace: OperationContext, session: ScanSession | None
) -> ScanSessionOut:
    if not _live(session):
        return ScanSessionOut(items=[], expires_at=None)
    assert session is not None
    items = (
        (
            await db.execute(
                select(ScanSessionItem)
                .where(_my_items(workspace))
                .order_by(ScanSessionItem.position.desc())
            )
        )
        .scalars()
        .all()
    )
    if not items:
        return ScanSessionOut(items=[], expires_at=None)
    things = {
        thing.id: thing
        for thing in (
            await db.execute(
                select(Thing)
                .where(
                    Thing.workspace_id == workspace.workspace_id,
                    Thing.id.in_([item.thing_id for item in items]),
                )
                .options(selectinload(Thing.tags))
            )
        ).scalars()
    }
    held = [item for item in items if item.thing_id in things]
    summaries = await presenters.summaries(
        db, workspace.workspace_id, [things[item.thing_id] for item in held], []
    )
    return ScanSessionOut.model_validate(
        {
            "items": [
                {"thing": summary, "added_at": item.added_at}
                for item, summary in zip(held, summaries, strict=True)
            ],
            "expires_at": _expires(session),
        }
    )


async def read(workspace: OperationContext, db: AsyncSession) -> ScanSessionOut:
    return await _out(db, workspace, await _session(db, workspace, lock=False))


async def add(
    payload: ScanSessionItemIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ScanSessionAddOut:
    async with uow_factory() as uow:
        # A Thing of another workspace, or none, starts nothing.
        await get_owned_thing(db, workspace.workspace_id, payload.thing_id)
        session = await _started(db, workspace)
        session.updated_at = now()
        held = (
            await db.execute(
                select(ScanSessionItem.thing_id).where(
                    _my_items(workspace), ScanSessionItem.thing_id == payload.thing_id
                )
            )
        ).scalar_one_or_none()
        added = held is None
        if added:
            if await _held(db, workspace) >= MAX_ITEMS:
                raise errors.scan_item_limit(MAX_ITEMS)
            try:
                # Added inside the savepoint: opening one flushes what is pending.
                async with db.begin_nested():
                    db.add(
                        ScanSessionItem(
                            workspace_id=workspace.workspace_id,
                            user_id=workspace.actor_id,
                            thing_id=payload.thing_id,
                            position=session.added,
                            added_at=now(),
                        )
                    )
                    session.added += 1
                    await db.flush()
            except IntegrityError:
                # Deleted by another request since it was read above: not found,
                # as if it were already.
                await get_owned_thing(db, workspace.workspace_id, payload.thing_id)
                raise
        await db.flush()
        result = ScanSessionAddOut(added=added, session=await _out(db, workspace, session))
        await uow.commit()
        return result


async def _after_removing(db: AsyncSession, workspace: OperationContext, session: ScanSession):
    """The session once some of it is out: over when nothing is left in it."""

    if await _held(db, workspace) == 0:
        await _end(db, workspace)
        return None
    session.updated_at = now()
    await db.flush()
    return session


async def remove(
    thing_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ScanSessionOut:
    async with uow_factory() as uow:
        session = await _session(db, workspace, lock=True)
        gone = 0
        if _live(session):
            gone = (
                await db.execute(
                    delete(ScanSessionItem).where(
                        _my_items(workspace), ScanSessionItem.thing_id == thing_id
                    )
                )
            ).rowcount
        if not gone:
            raise errors.scan_item_not_found()
        assert session is not None
        result = await _out(db, workspace, await _after_removing(db, workspace, session))
        await uow.commit()
        return result


async def remove_many(
    payload: ScanSessionRemoveIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ScanSessionOut:
    async with uow_factory() as uow:
        session = await _session(db, workspace, lock=True)
        if session is not None and _live(session):
            await db.execute(
                delete(ScanSessionItem).where(
                    _my_items(workspace), ScanSessionItem.thing_id.in_(payload.thing_ids)
                )
            )
            session = await _after_removing(db, workspace, session)
        result = await _out(db, workspace, session)
        await uow.commit()
        return result


async def clear(
    workspace: OperationContext, db: AsyncSession, uow_factory: UnitOfWorkFactory
) -> None:
    async with uow_factory() as uow:
        await _end(db, workspace)
        await uow.commit()
