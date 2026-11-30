"""Routes of a Thing's classes and built-in blocks, and its values of their fields."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.things import archive, builtin, class_links, field_values
from app.contracts.things import BuiltinBlock, ThingClassIn, ThingFieldValuesIn, ThingOut
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["things"])


@router.post(
    "/things/{thing_id}/classes",
    response_model=ThingOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.CLASS_NOT_FOUND),
)
async def apply_class(
    thing_id: UUID,
    payload: ThingClassIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Apply a class after the Thing's others; applying one it carries changes nothing."""

    return await class_links.apply_class(
        thing_id=thing_id,
        class_id=payload.class_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}/classes/{class_id}",
    response_model=ThingOut,
    responses=error_responses(
        errors.THING_NOT_FOUND, errors.CLASS_NOT_FOUND, errors.CLASS_NOT_APPLIED
    ),
)
async def remove_class(
    thing_id: UUID,
    class_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Its values of the class's fields go; Things in its slots stay inside, slot cleared."""

    return await class_links.remove_class(
        thing_id=thing_id,
        class_id=class_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/things/{thing_id}/builtin/{block}",
    response_model=ThingOut,
    responses=error_responses(errors.THING_NOT_FOUND),
)
async def add_builtin_class(
    thing_id: UUID,
    block: BuiltinBlock,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Show a built-in class again, empty; one already shown changes nothing."""

    return await builtin.add_block(
        thing_id=thing_id,
        block_key=block,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}/builtin/{block}",
    response_model=ThingOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.BUILTIN_NOT_SHOWN),
)
async def remove_builtin_class(
    thing_id: UUID,
    block: BuiltinBlock,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Clear the built-in class's values (quantity back to 1) and hide it.

    A later create or patch that writes a value into a hidden one shows it again.
    """

    return await builtin.remove_block(
        thing_id=thing_id,
        block_key=block,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.put(
    "/things/{thing_id}/fields",
    response_model=ThingOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.FIELD_NOT_APPLICABLE,
        errors.INVALID_NUMBER,
        errors.INVALID_URL,
        errors.INVALID_FIELD_VALUE,
    ),
)
async def set_field_values(
    thing_id: UUID,
    payload: ThingFieldValuesIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await field_values.set_values(
        thing_id=thing_id,
        values=payload.values,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/things/{thing_id}/archived-values/{archived_id}/restore",
    response_model=ThingOut,
    responses=error_responses(
        errors.THING_NOT_FOUND, errors.ARCHIVED_VALUE_NOT_FOUND, errors.ARCHIVED_VALUE_NO_FIELD
    ),
)
async def restore_archived_value(
    thing_id: UUID,
    archived_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Put an archived value back into the Thing's field of its name (of its own
    class first) in place of what that field holds; 409
    thing.archived_value_no_field when no field of the Thing reads it."""

    return await archive.restore(
        thing_id=thing_id,
        archived_id=archived_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}/archived-values/{archived_id}",
    response_model=ThingOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.ARCHIVED_VALUE_NOT_FOUND),
)
async def delete_archived_value(
    thing_id: UUID,
    archived_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Delete an archived value for good (it stays in the history)."""

    return await archive.delete_archived(
        thing_id=thing_id,
        archived_id=archived_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )
