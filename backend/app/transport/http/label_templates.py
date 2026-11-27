"""Routes of label templates: every member reads them and prints with them,
owners and editors change them and choose each label size's default."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.label_templates import commands
from app.contracts.label_templates import (
    LabelTemplateDefaultIn,
    LabelTemplateIn,
    LabelTemplateOut,
    LabelTemplatesOut,
)
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["label templates"])


@router.get("/label-templates", response_model=LabelTemplatesOut)
async def list_label_templates(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's own label templates, by name, and the template each
    label size starts with in the print dialog (``defaults``). The built-in
    templates are the app's and are not listed."""

    return await commands.list_templates(workspace, db)


@router.post(
    "/label-templates",
    response_model=LabelTemplateOut,
    status_code=201,
    responses=error_responses(
        errors.LABEL_TEMPLATE_INVALID,
        errors.LABEL_TEMPLATE_NAME_TAKEN,
        errors.LABEL_TEMPLATE_LIMIT,
    ),
)
async def create_label_template(
    payload: LabelTemplateIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """A template from its definition (``name``, ``size``, ``items``), under a
    name the workspace's templates do not have yet (any case). A definition
    that does not hold is a 422 listing every problem with where it is
    (``loc``: ``["body", "definition", "items", 2, "x"]``)."""

    return await commands.create_template(payload, workspace, db, mutation_uow_factory(db))


@router.put(
    "/label-templates/{template_id}",
    response_model=LabelTemplateOut,
    responses=error_responses(
        errors.LABEL_TEMPLATE_NOT_FOUND,
        errors.LABEL_TEMPLATE_INVALID,
        errors.LABEL_TEMPLATE_NAME_TAKEN,
    ),
)
async def update_label_template(
    template_id: UUID,
    payload: LabelTemplateIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The template's whole definition anew. Drawn for another label size
    now, it stops being the default of the size it was drawn for."""

    return await commands.update_template(
        template_id, payload, workspace, db, mutation_uow_factory(db)
    )


@router.delete(
    "/label-templates/{template_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(errors.LABEL_TEMPLATE_NOT_FOUND),
)
async def delete_label_template(
    template_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The template goes; a size it was the default of starts with the
    built-in "QR + code" again."""

    await commands.delete_template(template_id, workspace, db, mutation_uow_factory(db))
    return Response(status_code=204)


@router.put(
    "/label-template-defaults",
    response_model=LabelTemplatesOut,
    responses=error_responses(
        errors.LABEL_TEMPLATE_DEFAULT_INVALID, errors.LABEL_TEMPLATE_NOT_FOUND
    ),
)
async def set_label_template_default(
    payload: LabelTemplateDefaultIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The template a print starts with, the one last picked: for a label
    size (``12x40``) a built-in one (``builtin:big-code``), one of the
    workspace's drawn for that size (its id), or null for the built-in
    "QR + code"; for a sheet's label stock (``sheet:a4-3x8``) any of them."""

    return await commands.set_default(payload, workspace, db, mutation_uow_factory(db))
