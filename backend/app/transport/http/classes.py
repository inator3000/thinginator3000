from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.classes import commands, files, queries
from app.application.things import builtin
from app.contracts.class_files import (
    CLASS_FILE_MAX_CLASSES,
    ClassFileOut,
    ClassImportedOut,
    ClassImportIn,
    ClassImportPreviewIn,
    ClassImportPreviewOut,
)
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
        errors.CLASS_OPTION_IN_USE,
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
    "/classes/export",
    response_model=ClassFileOut,
    response_model_exclude_none=True,
    responses=error_responses(errors.CLASS_NOT_FOUND, errors.CLASS_EXPORT_TOO_MANY),
)
async def export_classes(
    class_id: list[UUID] = Query(
        default_factory=list,
        max_length=CLASS_FILE_MAX_CLASSES,
        description=(
            "The classes to export (repeat it), with every class they refer to (a slot's "
            "accepted classes, the class of a field one follows). None: every custom class."
        ),
    ),
    builtin_order: bool = Query(
        default=False,
        description=(
            "Also the built-in classes as the workspace changed them: the custom fields it "
            "added to each (the file is then version 2) and the order of their fields."
        ),
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Class definitions as a file (``kind: classes``, ``version: 1``): names,
    fields with their settings, defaults and what they follow, by key. No
    Things, no values, no ids. Import reads it back, into any workspace."""

    return await files.export_classes(
        class_ids=class_id, builtin_order=builtin_order, workspace=workspace, db=db
    )


@router.post(
    "/classes/import/preview",
    response_model=ClassImportPreviewOut,
    responses=error_responses(
        errors.CLASS_FILE_OUTSIDE,
        errors.CLASS_FILE_REFERENCE,
        errors.CLASS_NAME_RESERVED,
        errors.FIELD_SOURCE_INVALID,
    ),
)
async def preview_class_import(
    payload: ClassImportPreviewIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """What importing a classes file would do, saving nothing: the classes it
    adds, those whose key a class of the workspace has (a conflict, for
    Replace, Keep both or Skip), and each field the file gives a built-in
    class: here, new (Add or Skip) or a clash (Skip only, with the reason). A
    file of another version is a 422 naming it."""

    return await files.preview_import(file=payload.file, workspace=workspace, db=db)


@router.post(
    "/classes/import",
    response_model=ClassImportedOut,
    responses=error_responses(
        errors.CLASS_FILE_OUTSIDE,
        errors.CLASS_FILE_REFERENCE,
        errors.CLASS_IMPORT_UNRESOLVED,
        errors.CLASS_STALE,
        errors.CLASS_NAME_TAKEN,
        errors.CLASS_NAME_RESERVED,
        errors.CLASS_FIELD_TYPE_IN_USE,
        errors.CLASS_OPTION_IN_USE,
        errors.SLOT_MAX_BELOW_COUNT,
        errors.FIELD_DEFAULT_INVALID,
        errors.FIELD_SOURCE_INVALID,
    ),
)
async def import_classes(
    payload: ClassImportIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Import a classes file in one transaction: new classes are added, each
    conflict resolved as ``resolutions`` says, for the class the preview
    showed (its ``updated_at``; one changed since is a 409 ``class.stale``). Replace saves the class as the
    editor does (a field the file leaves out is deleted with its values, in
    the Things' history). A built-in class's field the workspace's lacks is
    added unless ``builtin_fields`` skips it; then the file's order applies to
    the fields there. Nothing is saved if any part is refused."""

    return await files.import_classes(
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
        errors.CLASS_OPTION_IN_USE,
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
            "are archived on them, Things in its slots stay inside). Without it such a delete answers 409 "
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
    discard_values: bool = Query(
        default=False,
        description=(
            "Drop the values of its fields from the Things it is removed from, and the "
            "values archived from it before, instead of keeping them as archived values."
        ),
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.delete_class(
        class_id=class_id,
        detach=detach,
        expected_things=expected_things,
        discard_values=discard_values,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )
