"""A Thing's values of its classes' text, number and url fields.

Every change writes the Thing's history in the same transaction, under the
workspace's tree lock (see ``tree.lock_tree``).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.classes import follow, state
from app.application.things import auto_names, presenters, tree
from app.application.things.history import event
from app.application.things.queries import get_owned_thing, reloaded_thing
from app.contracts.links import web_link
from app.contracts.things import FieldValueIn, ThingOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import ClassField, ThingFieldValue, utc_now

MAX_NUMBER = Decimal("1e18")
# What a number field keeps (``number_value``, ``Numeric(24, 6)``).
DECIMALS = 6
_STEP = Decimal(1).scaleb(-DECIMALS)


def parse_number(item: ClassField, text: str) -> Decimal:
    try:
        written = Decimal(text.strip().replace(",", "."))
        if not written.is_finite():
            raise InvalidOperation
        # Past the context's 28 digits quantize itself refuses.
        number = written.quantize(_STEP)
    except InvalidOperation:
        raise errors.invalid_number(item.name, item.id) from None
    if number != written:
        # 2.50000000 is 2.5; 0.0000001 would be stored as 0.
        raise errors.number_too_fine(item.name, item.id, DECIMALS)
    if not number.is_finite() or abs(number) >= MAX_NUMBER:
        raise errors.invalid_number(item.name, item.id)
    return number


async def write_values(
    db: AsyncSession,
    workspace_id: UUID,
    thing_id: UUID,
    classes: state.ThingClasses,
    values: list[FieldValueIn],
    changed: list[UUID] | None = None,
) -> list[dict]:
    """Store ``values`` and return what changed, for the history. A following
    field changed here by hand lives on its own on this Thing from now on;
    ``changed`` (if given) collects the ids of the fields that changed."""

    changes = []
    unfollowed = []
    for entry in values:
        found = classes.field(entry.field_id)
        if found is None or found[1].field_type == "item":
            raise errors.field_not_applicable()
        cls, item = found
        old = classes.value_text(item)
        text = entry.value.strip() if entry.value is not None else None
        number = None
        if text is not None and item.field_type == "number":
            number = parse_number(item, text)
            text = state.number_text(number)
        elif text is not None and item.field_type == "url":
            text = web_link(text)
            if text is None:
                raise errors.invalid_url(item.name, item.id)
        if text == old:
            continue
        current = classes.values.get(item.id)
        if text is None:
            await db.delete(current)
            classes.values.pop(item.id)
        elif current is None:
            current = ThingFieldValue(
                workspace_id=workspace_id, thing_id=thing_id, field_id=item.id
            )
            db.add(current)
            classes.values[item.id] = current
        if text is not None:
            current.text_value = text if item.field_type != "number" else None
            current.number_value = number
        changes.append(
            {"class": presenters.class_ref(cls), "field": item.name, "from": old, "to": text}
        )
        if changed is not None:
            changed.append(item.id)
        if item.follows_field_id is not None or item.follows_column is not None:
            unfollowed.append(item.id)
    await db.flush()
    if unfollowed:
        await follow.mark_unfollowed(db, workspace_id, thing_id, unfollowed)
    return changes


async def set_values(
    thing_id: UUID,
    values: list[FieldValueIn],
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # A class edit may change a field's type: it counts values under this lock.
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        classes = (await state.load(db, workspace_id, [thing.id]))[thing.id]
        changed: list[UUID] = []
        changes = await write_values(db, workspace_id, thing.id, classes, values, changed)
        changes += await follow.propagate(db, workspace_id, thing, changed)
        if changes:
            db.add(event(workspace_id, thing.id, "fields_changed", {"changes": changes}))
            thing.updated_at = utc_now()
            await db.flush()
            await auto_names.refresh(db, workspace_id, [thing.id])
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result
