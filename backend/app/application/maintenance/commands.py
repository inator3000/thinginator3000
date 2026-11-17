"""Adding, changing, completing and removing a Thing's maintenance entries
and the series that repeat them; each writes its history entry in the same
transaction.

A series has one open occurrence at most. Marking it done or skipping it
plans the next one in the same transaction, under the Thing's row lock, so
two at once never plan two (``ux_thing_maintenance_series_open`` would refuse
the second anyway).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import (
    maintenance_limit,
    maintenance_not_open,
    maintenance_not_repeating,
    maintenance_series_limit,
    maintenance_series_open_exists,
)
from app.application.maintenance.queries import (
    entry_out,
    is_open,
    owned_entry,
    owned_series,
    ref,
    series_out,
)
from app.application.maintenance.recurrence import next_on
from app.application.settings.commands import default_currency
from app.application.things.history import event
from app.application.things.queries import get_owned_thing
from app.application.things.value import CENT
from app.contracts.maintenance import (
    MAINTENANCE_MAX,
    MAINTENANCE_SERIES_MAX,
    MaintenanceDeletedOut,
    MaintenanceDoneIn,
    MaintenanceDoneOut,
    MaintenanceIn,
    MaintenanceOut,
    MaintenancePatch,
    MaintenanceSeriesOut,
    MaintenanceSeriesPatch,
    MaintenanceSkipIn,
    MaintenanceSkippedOut,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import MaintenanceSeries, ThingMaintenance, utc_now

# Fields whose old and new values an update's history entry records; notes
# only say that they changed.
_RECORDED_FIELDS = ("title", "cost", "currency", "scheduled_on", "done_on")
_RECORDED_RULE = ("title", "cost", "currency", "every", "unit", "anchor")


async def _money(
    db: AsyncSession, workspace_id: UUID, cost: Any, currency: str | None
) -> tuple[Any, str | None]:
    """A cost keeps its currency, the workspace's default when it names none;
    no cost, no currency."""

    if cost is None:
        return None, None
    return Decimal(cost).quantize(CENT), currency or await default_currency(db, workspace_id)


async def _held(db: AsyncSession, model: Any, workspace_id: UUID, thing_id: UUID) -> int:
    return (
        await db.execute(
            select(func.count()).where(
                model.workspace_id == workspace_id, model.thing_id == thing_id
            )
        )
    ).scalar_one()


async def _room_for(db: AsyncSession, workspace_id: UUID, thing_id: UUID, more: int) -> None:
    """``more`` entries still fit the Thing, or nothing changes (409)."""

    if await _held(db, ThingMaintenance, workspace_id, thing_id) + more > MAINTENANCE_MAX:
        raise maintenance_limit(MAINTENANCE_MAX)


def _next_ref(entry: ThingMaintenance | None) -> dict | None:
    return None if entry is None else {"id": entry.id, "scheduled_on": entry.scheduled_on}


async def _plan_next(
    db: AsyncSession, series: MaintenanceSeries, closed: ThingMaintenance, closed_on: date
) -> ThingMaintenance | None:
    """The series' next occurrence after ``closed``, from its template; none
    past the last day a date holds."""

    day = next_on(
        every=series.every,
        unit=series.unit,
        anchor=series.anchor,
        starts_on=series.starts_on,
        scheduled_on=closed.scheduled_on,
        closed_on=closed_on,
    )
    if day is None:
        return None
    entry = _occurrence(series, day)
    db.add(entry)
    await db.flush()
    return entry


def _occurrence(series: MaintenanceSeries, day: date) -> ThingMaintenance:
    """An open occurrence of ``series`` on ``day``, from its template."""

    return ThingMaintenance(
        workspace_id=series.workspace_id,
        thing_id=series.thing_id,
        series_id=series.id,
        title=series.title,
        notes=series.notes,
        cost=series.cost,
        currency=series.currency,
        scheduled_on=day,
    )


async def _series_of(
    db: AsyncSession, workspace_id: UUID, entry: ThingMaintenance
) -> MaintenanceSeries | None:
    """The series ``entry`` is an occurrence of, in its own workspace only."""

    if entry.series_id is None:
        return None
    return await owned_series(db, workspace_id, entry.thing_id, entry.series_id)


async def _close(
    db: AsyncSession,
    workspace_id: UUID,
    entry: ThingMaintenance,
    closed_on: date,
) -> ThingMaintenance | None:
    """Checks that the next occurrence fits and plans it; call after
    ``entry`` got its done or skipped day."""

    series = await _series_of(db, workspace_id, entry)
    if series is None:
        return None
    await _room_for(db, workspace_id, entry.thing_id, 1)
    await db.flush()
    return await _plan_next(db, series, entry, closed_on)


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
        repeat = payload.repeat
        planned_too = repeat is not None and payload.done_on is not None
        await _room_for(db, workspace_id, thing.id, 2 if planned_too else 1)
        cost, currency = await _money(db, workspace_id, payload.cost, payload.currency)
        series = None
        if repeat is not None:
            if await _held(db, MaintenanceSeries, workspace_id, thing.id) >= MAINTENANCE_SERIES_MAX:
                raise maintenance_series_limit(MAINTENANCE_SERIES_MAX)
            series = MaintenanceSeries(
                workspace_id=workspace_id,
                thing_id=thing.id,
                title=payload.title,
                notes=payload.notes,
                cost=cost,
                currency=currency,
                every=repeat.every,
                unit=repeat.unit,
                anchor=repeat.anchor,
                starts_on=payload.scheduled_on or payload.done_on or utc_now().date(),
            )
            db.add(series)
            await db.flush()
        entry = ThingMaintenance(
            workspace_id=workspace_id,
            thing_id=thing.id,
            series_id=None if series is None else series.id,
            title=payload.title,
            notes=payload.notes,
            cost=cost,
            currency=currency,
            scheduled_on=payload.scheduled_on,
            done_on=payload.done_on,
        )
        db.add(entry)
        await db.flush()
        following = None
        if series is not None and payload.done_on is not None:
            following = await _plan_next(db, series, entry, payload.done_on)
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
                }
                | ({} if series is None else {"next": _next_ref(following)}),
            )
        )
        if series is not None:
            db.add(event(workspace_id, thing.id, "maintenance_series_added", _rule(series)))
        result = MaintenanceOut.model_validate(entry_out(entry))
        await uow.commit()
        return result


def _rule(series: MaintenanceSeries) -> dict:
    return {
        "series": ref(series),
        "every": series.every,
        "unit": series.unit,
        "anchor": series.anchor,
        "starts_on": series.starts_on,
    }


async def update_entry(
    thing_id: UUID,
    entry_id: UUID,
    payload: MaintenancePatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceOut:
    """Only the fields sent change. Setting ``done_on`` on a planned entry
    completes it (a ``maintenance_done`` history entry) and, for a series'
    occurrence, plans the next; any other change is a
    ``maintenance_updated`` one."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        entry = await owned_entry(db, workspace_id, thing.id, entry_id)
        patch = payload.model_dump(exclude_unset=True)
        if "done_on" in patch and entry.skipped_on is not None:
            raise maintenance_not_open()
        completed = is_open(entry) and patch.get("done_on") is not None
        reopened = entry.done_on is not None and "done_on" in patch and patch["done_on"] is None
        if reopened and entry.series_id is not None:
            await _no_open_occurrence(db, workspace_id, entry)
        patch["cost"], patch["currency"] = await _money(
            db, workspace_id, patch.get("cost", entry.cost), patch.get("currency", entry.currency)
        )
        changes = _apply(entry, patch)
        notes_changed = "notes" in patch and patch["notes"] != entry.notes
        if notes_changed:
            entry.notes = patch["notes"]
        following = await _close(db, workspace_id, entry, entry.done_on) if completed else None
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
                    }
                    | ({"next": _next_ref(following)} if completed and entry.series_id else {}),
                )
            )
        await db.flush()
        result = MaintenanceOut.model_validate(entry_out(entry))
        await uow.commit()
        return result


def _apply(entry: ThingMaintenance, patch: dict) -> dict:
    changes = {}
    for field in _RECORDED_FIELDS:
        if field in patch and patch[field] != getattr(entry, field):
            changes[field] = {"from": getattr(entry, field), "to": patch[field]}
            setattr(entry, field, patch[field])
    return changes


async def _no_open_occurrence(
    db: AsyncSession, workspace_id: UUID, entry: ThingMaintenance
) -> None:
    """Un-doing an occurrence while its series has another open one would
    leave two: the user deletes that one first (409)."""

    other = (
        await db.execute(
            select(ThingMaintenance.id).where(
                ThingMaintenance.workspace_id == workspace_id,
                ThingMaintenance.series_id == entry.series_id,
                ThingMaintenance.id != entry.id,
                ThingMaintenance.done_on.is_(None),
                ThingMaintenance.skipped_on.is_(None),
            )
        )
    ).first()
    if other is not None:
        raise maintenance_series_open_exists()


async def mark_done(
    thing_id: UUID,
    entry_id: UUID,
    payload: MaintenanceDoneIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceDoneOut:
    """Marks an open entry done; a series' occurrence plans its next one."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        entry = await owned_entry(db, workspace_id, thing.id, entry_id)
        if not is_open(entry):
            raise maintenance_not_open()
        patch = payload.model_dump(exclude_unset=True)
        if "cost" in patch or "currency" in patch:
            patch["cost"], patch["currency"] = await _money(
                db,
                workspace_id,
                patch.get("cost", entry.cost),
                patch.get("currency", entry.currency),
            )
        changes = _apply(entry, patch)
        notes_changed = "notes" in patch and patch["notes"] != entry.notes
        if notes_changed:
            entry.notes = patch["notes"]
        following = await _close(db, workspace_id, entry, payload.done_on)
        db.add(
            event(
                workspace_id,
                thing.id,
                "maintenance_done",
                {
                    "maintenance": ref(entry),
                    "fields": [*changes, *(["notes"] if notes_changed else [])],
                    "changes": changes,
                }
                | ({"next": _next_ref(following)} if entry.series_id else {}),
            )
        )
        await db.flush()
        result = MaintenanceDoneOut(
            done=MaintenanceOut.model_validate(entry_out(entry)),
            next=None if following is None else MaintenanceOut.model_validate(entry_out(following)),
        )
        await uow.commit()
        return result


async def skip_entry(
    thing_id: UUID,
    entry_id: UUID,
    payload: MaintenanceSkipIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceSkippedOut:
    """Skips a series' open occurrence and plans the next one."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        entry = await owned_entry(db, workspace_id, thing.id, entry_id)
        if not is_open(entry):
            raise maintenance_not_open()
        if entry.series_id is None:
            raise maintenance_not_repeating()
        entry.skipped_on = payload.on
        following = await _close(db, workspace_id, entry, payload.on)
        db.add(
            event(
                workspace_id,
                thing.id,
                "maintenance_skipped",
                {
                    "maintenance": ref(entry),
                    "skipped_on": entry.skipped_on,
                    "next": _next_ref(following),
                },
            )
        )
        await db.flush()
        result = MaintenanceSkippedOut(
            skipped=MaintenanceOut.model_validate(entry_out(entry)),
            next=None if following is None else MaintenanceOut.model_validate(entry_out(following)),
        )
        await uow.commit()
        return result


async def remove_entry(
    thing_id: UUID,
    entry_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceDeletedOut:
    """Deletes one entry. A series whose last occurrence it was goes with it:
    a series lives in its occurrences (an import brings none without one).
    One that keeps its history waits for ``next_on`` or an un-done one."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        entry = await owned_entry(db, workspace_id, thing.id, entry_id)
        db.add(
            event(
                workspace_id,
                thing.id,
                "maintenance_removed",
                {"maintenance": ref(entry), "done_on": entry.done_on},
            )
        )
        series = (
            None
            if entry.series_id is None
            else await db.scalar(
                select(MaintenanceSeries).where(
                    MaintenanceSeries.id == entry.series_id,
                    MaintenanceSeries.workspace_id == workspace_id,
                )
            )
        )
        await db.delete(entry)
        await db.flush()
        if series is not None and not await _has_occurrences(db, workspace_id, series):
            db.add(
                event(
                    workspace_id,
                    thing.id,
                    "maintenance_series_removed",
                    {"series": ref(series), "removed": None},
                )
            )
            await db.delete(series)
        await uow.commit()
    return MaintenanceDeletedOut(ok=True)


async def _has_occurrences(db: AsyncSession, workspace_id: UUID, series: MaintenanceSeries) -> bool:
    return (
        await db.execute(
            select(ThingMaintenance.id).where(
                ThingMaintenance.workspace_id == workspace_id,
                ThingMaintenance.series_id == series.id,
            )
        )
    ).first() is not None


async def _open_occurrence(
    db: AsyncSession, workspace_id: UUID, series: MaintenanceSeries
) -> ThingMaintenance | None:
    return (
        await db.execute(
            select(ThingMaintenance).where(
                ThingMaintenance.workspace_id == workspace_id,
                ThingMaintenance.series_id == series.id,
                ThingMaintenance.done_on.is_(None),
                ThingMaintenance.skipped_on.is_(None),
            )
        )
    ).scalar_one_or_none()


async def update_series(
    thing_id: UUID,
    series_id: UUID,
    payload: MaintenanceSeriesPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceSeriesOut:
    """The series' rule and template; its title and notes reach its open
    occurrence too. A new rule plans from the next Mark done on. ``next_on``
    plans the open occurrence of a series that has none."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        series = await owned_series(db, workspace_id, thing.id, series_id)
        patch = payload.model_dump(exclude_unset=True)
        if "cost" in patch or "currency" in patch:
            patch["cost"], patch["currency"] = await _money(
                db,
                workspace_id,
                patch.get("cost", series.cost),
                patch.get("currency", series.currency),
            )
        changes = {}
        for field in _RECORDED_RULE:
            if field in patch and patch[field] != getattr(series, field):
                changes[field] = {"from": getattr(series, field), "to": patch[field]}
                setattr(series, field, patch[field])
        notes_changed = "notes" in patch and patch["notes"] != series.notes
        if notes_changed:
            series.notes = patch["notes"]
        current = await _open_occurrence(db, workspace_id, series)
        if current is not None:
            if "next_on" in patch:
                raise maintenance_series_open_exists()
            if "title" in patch:
                current.title = series.title
            if "notes" in patch:
                current.notes = series.notes
        elif "next_on" in patch:
            await _room_for(db, workspace_id, thing.id, 1)
            await db.flush()
            current = _occurrence(series, patch["next_on"])
            db.add(current)
            await db.flush()
            changes["next"] = {"from": None, "to": _next_ref(current)}
        if changes or notes_changed:
            db.add(
                event(
                    workspace_id,
                    thing.id,
                    "maintenance_series_updated",
                    {
                        "series": ref(series),
                        "fields": [*changes, *(["notes"] if notes_changed else [])],
                        "changes": changes,
                    },
                )
            )
        await db.flush()
        await db.refresh(series)
        result = MaintenanceSeriesOut.model_validate(
            series_out(series, None if current is None else current.id)
        )
        await uow.commit()
        return result


async def remove_series(
    thing_id: UUID,
    series_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> MaintenanceDeletedOut:
    """Stops repeating: the series and its open occurrence go; its done and
    skipped occurrences stay, as one-offs."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        series = await owned_series(db, workspace_id, thing.id, series_id)
        current = await _open_occurrence(db, workspace_id, series)
        db.add(
            event(
                workspace_id,
                thing.id,
                "maintenance_series_removed",
                {"series": ref(series), "removed": None if current is None else ref(current)},
            )
        )
        owned = (
            ThingMaintenance.workspace_id == workspace_id,
            ThingMaintenance.series_id == series.id,
        )
        if current is not None:
            await db.execute(delete(ThingMaintenance).where(ThingMaintenance.id == current.id))
        await db.execute(update(ThingMaintenance).where(*owned).values(series_id=None))
        await db.delete(series)
        await uow.commit()
    return MaintenanceDeletedOut(ok=True)
