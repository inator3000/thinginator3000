from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.classes import commands, queries
from app.application.things import builtin
from app.contracts.classes import (
    BuiltinClassIn,
    ClassDeletedOut,
    ClassIn,
    ClassListOut,
    ClassOut,
    ClassUpdateIn,
)
from app.contracts.things import BuiltinBlock, BuiltinClassesOut, BuiltinClassOut
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["classes"])


@router.get("/classes/builtin", response_model=BuiltinClassesOut)
async def builtin_classes(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Details and Purchase & warranty: every Thing has their fields, each Thing
    shows them or not. Their own fields cannot be renamed, retyped or deleted;
    the workspace may hide some and add custom fields."""

    return await builtin.builtin_classes(workspace=workspace, db=db)


@router.put(
    "/classes/builtin/{block}",
    response_model=BuiltinClassOut,
    responses=error_responses(
        errors.BUILTIN_FIELD_LOCKED,
        errors.BUILTIN_FIELD_NAME_TAKEN,
        errors.BUILTIN_ORDER_INVALID,
        errors.CLASS_FIELD_UNKNOWN,
        errors.CLASS_FIELD_TYPE_IN_USE,
        errors.CLASS_STALE,
    ),
)
async def update_builtin_class(
    block: BuiltinBlock,
    payload: BuiltinClassIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Which of the block's own fields the workspace's pages leave out (their
    values stay), and its custom fields (deleting one drops its values). A
    block changed since the editor read it (``updated_at``) is a 409
    ``class.stale`` and nothing is saved."""

    return await builtin.update_builtin(
        block_key=block,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.get("/classes", response_model=ClassListOut)
async def list_classes(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.list_classes(workspace=workspace, db=db)


@router.post(
    "/classes",
    response_model=ClassOut,
    status_code=201,
    responses=error_responses(
        errors.CLASS_NAME_TAKEN,
        errors.CLASS_NAME_RESERVED,
        errors.ACCEPTS_CLASS_NOT_FOUND,
        errors.CLASS_FIELD_UNKNOWN,
    ),
)
async def create_class(
    payload: ClassIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.create_class(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.get(
    "/classes/{class_id}",
    response_model=ClassOut,
    responses=error_responses(errors.CLASS_NOT_FOUND),
)
async def get_class(
    class_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.get_class(class_id=class_id, workspace=workspace, db=db)


@router.put(
    "/classes/{class_id}",
    response_model=ClassOut,
    responses=error_responses(
        errors.CLASS_NOT_FOUND,
        errors.CLASS_NAME_TAKEN,
        errors.CLASS_NAME_RESERVED,
        errors.ACCEPTS_CLASS_NOT_FOUND,
        errors.CLASS_FIELD_UNKNOWN,
        errors.CLASS_FIELD_TYPE_IN_USE,
        errors.SLOT_MAX_BELOW_COUNT,
        errors.CLASS_STALE,
    ),
)
async def update_class(
    class_id: UUID,
    payload: ClassUpdateIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The whole class: a field the request leaves out is deleted with its
    values. A class saved since the editor read it (``updated_at``) is a 409
    ``class.stale`` and nothing is saved."""

    return await commands.update_class(
        class_id=class_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/classes/{class_id}",
    response_model=ClassDeletedOut,
    responses=error_responses(
        errors.CLASS_NOT_FOUND, errors.CLASS_IN_USE, errors.CLASS_USE_CHANGED
    ),
)
async def delete_class(
    class_id: UUID,
    detach: bool = Query(
        default=False,
        description=(
            "Remove the class from the Things that carry it (their values of its fields "
            "go, Things in its slots stay inside). Without it such a delete answers 409 "
            "class.in_use."
        ),
    ),
    expected_things: int | None = Query(
        default=None,
        ge=0,
        description=(
            "With detach=true: how many Things the confirm said carry it (its "
            "things_count). Another number now answers 409 class.use_changed and "
            "deletes nothing."
        ),
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.delete_class(
        class_id=class_id,
        detach=detach,
        expected_things=expected_things,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )
