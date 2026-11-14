"""Listing, creating, changing and deleting a workspace's saved views."""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.things.queries import get_owned_thing
from app.contracts.saved_views import (
    SavedViewDeletedOut,
    SavedViewIn,
    SavedViewListOut,
    SavedViewOut,
    SavedViewPatch,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import SavedView, name_key

MAX_VIEWS = 100
_STATE = ("q", "status", "place_id", "tag", "view", "columns", "sort", "sort_field", "direction")


def _out(view: SavedView) -> SavedViewOut:
    return SavedViewOut.model_validate(
        {
            "id": view.id,
            "name": view.name,
            **{name: getattr(view, name) for name in _STATE},
            "created_at": view.created_at,
            "updated_at": view.updated_at,
        }
    )


async def _owned(db: AsyncSession, workspace_id: UUID, view_id: UUID) -> SavedView:
    return await workspace_owned_row_or_error(
        db,
        SavedView,
        view_id,
        workspace_id,
        error_factory=lambda _detail: errors.view_not_found(),
        detail="Saved view not found",
        for_update=True,
    )


async def _name_free(
    db: AsyncSession, workspace_id: UUID, name: str, own_id: UUID | None = None
) -> None:
    taken = (
        await db.execute(
            select(SavedView.id).where(
                SavedView.workspace_id == workspace_id, SavedView.name_key == name_key(name)
            )
        )
    ).scalar_one_or_none()
    if taken is not None and taken != own_id:
        raise errors.view_name_taken()


async def _place_exists(db: AsyncSession, workspace_id: UUID, place_id: UUID | None) -> None:
    # Another workspace's Thing answers like one that never existed.
    if place_id is not None:
        await get_owned_thing(db, workspace_id, place_id)


async def _flush(db: AsyncSession) -> None:
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError:
        # Another request took the name first.
        raise errors.view_name_taken() from None


async def list_views(workspace: OperationContext, db: AsyncSession) -> SavedViewListOut:
    views = (
        await db.execute(
            select(SavedView)
            .where(SavedView.workspace_id == workspace.workspace_id)
            .order_by(SavedView.name_key, SavedView.id)
        )
    ).scalars()
    return SavedViewListOut(items=[_out(view) for view in views])


async def create_view(
    payload: SavedViewIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> SavedViewOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        held = (
            await db.execute(select(func.count()).where(SavedView.workspace_id == workspace_id))
        ).scalar_one()
        if held >= MAX_VIEWS:
            raise errors.view_limit(MAX_VIEWS)
        await _name_free(db, workspace_id, payload.name)
        await _place_exists(db, workspace_id, payload.place_id)
        view = SavedView(workspace_id=workspace_id, name=payload.name)
        for name in _STATE:
            setattr(view, name, getattr(payload, name))
        db.add(view)
        await _flush(db)
        await db.refresh(view)
        result = _out(view)
        await uow.commit()
        return result


async def update_view(
    view_id: UUID,
    payload: SavedViewPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> SavedViewOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        view = await _owned(db, workspace_id, view_id)
        sent = payload.model_fields_set
        if "place_id" in sent:
            await _place_exists(db, workspace_id, payload.place_id)
        if "name" in sent and payload.name is not None:
            await _name_free(db, workspace_id, payload.name, view.id)
            view.name = payload.name
        for name in _STATE:
            if name in sent:
                setattr(view, name, getattr(payload, name))
        # A sort sent alone takes its own field and direction, not the old sort's.
        if "sort" in sent and "sort_field" not in sent:
            view.sort_field = None
        if "sort" in sent and "direction" not in sent:
            view.direction = None
        await _flush(db)
        await db.refresh(view)
        result = _out(view)
        await uow.commit()
        return result


async def delete_view(
    view_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> SavedViewDeletedOut:
    async with uow_factory() as uow:
        view = await _owned(db, workspace.workspace_id, view_id)
        await db.delete(view)
        await uow.commit()
        return SavedViewDeletedOut(id=view_id)
