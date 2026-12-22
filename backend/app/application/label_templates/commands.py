"""A workspace's label templates and the one each label size starts with.

Every member reads them and prints with them; owners and editors add,
change and delete them and choose the defaults (the routes' policy): the
template last picked for a Niimbot label size (``12x40``) or for a sheet's
label stock on Sheets & PDF (``sheet:a4-3x8``), so it follows the workspace
from device to device. A
definition is checked whole before anything is written
(``definition.check_definition``): one that does not hold is
``LabelTemplateInvalid`` with every problem and where it is.
"""

from __future__ import annotations

import re
from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.label_templates.definition import check_definition, parse_size
from app.contracts.label_templates import (
    LabelTemplateDefaultIn,
    LabelTemplateIn,
    LabelTemplateOut,
    LabelTemplatesOut,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import LabelTemplate, LabelTemplateDefault, Workspace, name_key

MAX_TEMPLATES = 100
# The print dialog's built-in templates (frontend/src/lib/niimbot/builtins.ts).
BUILTINS = ("qr-code", "qr-name-code", "qr-name-place", "big-code", "name-only", "qr-code-3")
BUILTIN = "builtin:"
# A sheet's label stock on Sheets & PDF (frontend/src/lib/labels.ts), as
# ``sheet:a4-3x8``: it takes a template of any size, scaled to its label.
SHEET = "sheet:"
_SHEET_STOCK = re.compile(r"[a-z0-9][a-z0-9-]{0,9}")


def _out(row: LabelTemplate) -> LabelTemplateOut:
    return LabelTemplateOut(
        id=row.id,
        name=row.name,
        size=row.size,
        definition=row.definition,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _owned(db: AsyncSession, workspace_id: UUID, template_id: UUID) -> LabelTemplate:
    return await workspace_owned_row_or_error(
        db,
        LabelTemplate,
        template_id,
        workspace_id,
        error_factory=lambda _detail: errors.label_template_not_found(),
        detail="Label template not found",
        for_update=True,
    )


def _answerable(text: str) -> str:
    """``text`` as a reply can carry it: half a character reads ``?``."""

    return text.encode("utf-8", "replace").decode()


def _checked(payload: LabelTemplateIn):
    checked, problems = check_definition(payload.definition)
    if checked is None:
        # A problem names what was sent: an unknown key, an unknown field.
        raise errors.LabelTemplateInvalid(
            [
                (
                    tuple(_answerable(part) if isinstance(part, str) else part for part in where),
                    _answerable(message),
                )
                for where, message in problems
            ]
        )
    return checked


async def _name_free(
    db: AsyncSession, workspace_id: UUID, name: str, own_id: UUID | None = None
) -> None:
    taken = (
        await db.execute(
            select(LabelTemplate.id).where(
                LabelTemplate.workspace_id == workspace_id,
                LabelTemplate.name_key == name_key(name),
            )
        )
    ).scalar_one_or_none()
    if taken is not None and taken != own_id:
        raise errors.label_template_name_taken()


async def _flush(db: AsyncSession) -> None:
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError:
        # Another request took the name first.
        raise errors.label_template_name_taken() from None


async def _defaults(db: AsyncSession, workspace_id: UUID) -> dict[str, str]:
    rows = (
        await db.execute(
            select(LabelTemplateDefault)
            .where(LabelTemplateDefault.workspace_id == workspace_id)
            .order_by(LabelTemplateDefault.size)
        )
    ).scalars()
    return {
        row.size: f"{BUILTIN}{row.builtin}" if row.builtin else str(row.template_id) for row in rows
    }


async def list_templates(workspace: OperationContext, db: AsyncSession) -> LabelTemplatesOut:
    rows = (
        await db.execute(
            select(LabelTemplate)
            .where(LabelTemplate.workspace_id == workspace.workspace_id)
            .order_by(LabelTemplate.name_key, LabelTemplate.id)
        )
    ).scalars()
    return LabelTemplatesOut(
        items=[_out(row) for row in rows],
        defaults=await _defaults(db, workspace.workspace_id),
    )


async def create_template(
    payload: LabelTemplateIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> LabelTemplateOut:
    checked = _checked(payload)
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # One add at a time per workspace, so two at the limit do not both fit.
        await db.execute(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())
        held = (
            await db.execute(select(func.count()).where(LabelTemplate.workspace_id == workspace_id))
        ).scalar_one()
        if held >= MAX_TEMPLATES:
            raise errors.label_template_limit(MAX_TEMPLATES)
        await _name_free(db, workspace_id, checked.name)
        row = LabelTemplate(
            workspace_id=workspace_id,
            name=checked.name,
            size=checked.size.key,
            definition=checked.definition,
        )
        db.add(row)
        await _flush(db)
        await db.refresh(row)
        result = _out(row)
        await uow.commit()
        return result


async def update_template(
    template_id: UUID,
    payload: LabelTemplateIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> LabelTemplateOut:
    checked = _checked(payload)
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        row = await _owned(db, workspace_id, template_id)
        await _name_free(db, workspace_id, checked.name, row.id)
        row.name = checked.name
        if row.size != checked.size.key:
            # A size's default is a template drawn for that size: one redrawn
            # for another is no longer it. A sheet stock's scales it, and keeps it.
            await db.execute(
                delete(LabelTemplateDefault).where(
                    LabelTemplateDefault.template_id == row.id,
                    LabelTemplateDefault.size.not_like(f"{SHEET}%"),
                )
            )
        row.size = checked.size.key
        row.definition = checked.definition
        await _flush(db)
        await db.refresh(row)
        result = _out(row)
        await uow.commit()
        return result


async def delete_template(
    template_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    """A size it was the default of starts with ``builtin:qr-code`` again."""

    async with uow_factory() as uow:
        row = await _owned(db, workspace.workspace_id, template_id)
        await db.execute(
            delete(LabelTemplateDefault).where(LabelTemplateDefault.template_id == row.id)
        )
        await db.delete(row)
        await db.flush()
        await uow.commit()


def _default_key(value: str) -> str:
    """A label size as ``12x40``, or a sheet stock as ``sheet:a4-3x8``."""

    if value.startswith(SHEET):
        if _SHEET_STOCK.fullmatch(value[len(SHEET) :]):
            return value
        raise errors.label_template_default_invalid(
            "a sheet's stock is sheet:<stock>, as sheet:a4-3x8"
        )
    size = parse_size(value)
    if size is None:
        raise errors.label_template_default_invalid("size is across × along in mm, as 12x40")
    return size.key


async def set_default(
    payload: LabelTemplateDefaultIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> LabelTemplatesOut:
    key = _default_key(payload.size)
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # One change of a workspace's defaults at a time: two at once for one
        # size would each delete and add its row.
        await db.execute(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())
        builtin: str | None = None
        template_id: UUID | None = None
        ref = payload.template
        if ref is not None and ref.startswith(BUILTIN):
            builtin = ref[len(BUILTIN) :]
            if builtin not in BUILTINS:
                raise errors.label_template_default_invalid(
                    f"No built-in template “{builtin}”: {', '.join(BUILTINS)}"
                )
        elif ref is not None:
            try:
                template_id = UUID(ref)
            except ValueError:
                raise errors.label_template_default_invalid(
                    "template is builtin:<id> or a template's id"
                ) from None
            row = await _owned(db, workspace_id, template_id)
            if not key.startswith(SHEET) and row.size != key:
                raise errors.label_template_default_invalid(
                    f"“{row.name}” is drawn for {row.size} labels, not {key}"
                )
        await db.execute(
            delete(LabelTemplateDefault).where(
                LabelTemplateDefault.workspace_id == workspace_id,
                LabelTemplateDefault.size == key,
            )
        )
        if ref is not None:
            db.add(
                LabelTemplateDefault(
                    workspace_id=workspace_id,
                    size=key,
                    builtin=builtin,
                    template_id=template_id,
                )
            )
        await db.flush()
        result = LabelTemplatesOut(
            items=(await list_templates(workspace, db)).items,
            defaults=await _defaults(db, workspace_id),
        )
        await uow.commit()
        return result
