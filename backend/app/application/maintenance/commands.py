"""Adding, changing and removing a Thing's maintenance entries; each writes
its history entry in the same transaction."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import maintenance_limit
from app.application.maintenance.queries import entry_out, owned_entry, ref
from app.application.settings.commands import default_currency
from app.application.things.history import event
from app.application.things.queries import get_owned_thing
from app.application.things.value import CENT
from app.contracts.maintenance import (
    MAINTENANCE_MAX,
    MaintenanceDeletedOut,
    MaintenanceIn,
    MaintenanceOut,
    MaintenancePatch,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import ThingMaintenance

# Fields whose old and new values an update's history entry records; notes
# only say that they changed.
_RECORDED_FIELDS = ("title", "cost", "currency", "scheduled_on", "done_on")


async def _money(
    db: AsyncSession, workspace_id: UUID, cost: Any, currency: str | None
) -> tuple[Any, str | None]:
    """A cost keeps its currency, the workspace's default when it names none;
    no cost, no currency."""

    if cost is None:
        return None, None
    return Decimal(cost).quantize(CENT), currency or await default_currency(db, workspace_id)


async def add_entry(
    thing_id: UUID,
    payload: MaintenanceIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # The Thing's row lock makes two adds count one after the other.
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        held = (
            await db.execute(
                select(func.count()).where(
                    ThingMaintenance.workspace_id == workspace_id,
                    ThingMaintenance.thing_id == thing.id,
                )
            )
        ).scalar_one()
        if held >= MAINTENANCE_MAX:
            raise maintenance_limit(MAINTENANCE_MAX)
        cost, currency = await _money(db, workspace_id, payload.cost, payload.currency)
        entry = ThingMaintenance(
            workspace_id=workspace_id,
            thing_id=thing.id,
            title=payload.title,
            notes=payload.notes,
            cost=cost,
            currency=currency,
            scheduled_on=payload.scheduled_on,
            done_on=payload.done_on,
        )
        db.add(entry)
        await db.flush()
        db.add(
            event(
                workspace_id,
                thing.id,
                "maintenance_added",
                {
                    "maintenance": ref(entry),
                    "cost": entry.cost,
                    "currency": entry.currency,
                    "scheduled_on": entry.scheduled_on,
                    "done_on": entry.done_on,
                },
            )
        )
        result = MaintenanceOut.model_validate(entry_out(entry))
        await uow.commit()
        return result


async def update_entry(
    thing_id: UUID,
    entry_id: UUID,
    payload: MaintenancePatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceOut:
    """Only the fields sent change. Setting ``done_on`` on a planned entry
    completes it (a ``maintenance_done`` history entry); any other change is
    a ``maintenance_updated`` one."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id)
        entry = await owned_entry(db, workspace_id, thing.id, entry_id)
        patch = payload.model_dump(exclude_unset=True)
        patch["cost"], patch["currency"] = await _money(
            db, workspace_id, patch.get("cost", entry.cost), patch.get("currency", entry.currency)
        )
        completed = entry.done_on is None and patch.get("done_on") is not None
        changes = {}
        for field in _RECORDED_FIELDS:
            if field in patch and patch[field] != getattr(entry, field):
                changes[field] = {"from": getattr(entry, field), "to": patch[field]}
                setattr(entry, field, patch[field])
        notes_changed = "notes" in patch and patch["notes"] != entry.notes
        if notes_changed:
            entry.notes = patch["notes"]
        if changes or notes_changed:
            db.add(
                event(
                    workspace_id,
                    thing.id,
                    "maintenance_done" if completed else "maintenance_updated",
                    {
                        "maintenance": ref(entry),
                        "fields": [*changes, *(["notes"] if notes_changed else [])],
                        "changes": changes,
                    },
                )
            )
        await db.flush()
        result = MaintenanceOut.model_validate(entry_out(entry))
        await uow.commit()
        return result


async def remove_entry(
    thing_id: UUID,
    entry_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceDeletedOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id)
        entry = await owned_entry(db, workspace_id, thing.id, entry_id)
        db.add(
            event(
                workspace_id,
                thing.id,
                "maintenance_removed",
                {"maintenance": ref(entry), "done_on": entry.done_on},
            )
        )
        await db.delete(entry)
        await uow.commit()
    return MaintenanceDeletedOut(ok=True)
