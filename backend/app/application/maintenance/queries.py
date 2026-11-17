"""A Thing's maintenance entries and repeating series as its page lists
them, and what they cost."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import maintenance_not_found, maintenance_series_not_found
from app.application.settings.commands import default_currency
from app.application.things.queries import get_owned_thing
from app.application.things.value import CENT
from app.contracts.maintenance import MAINTENANCE_MAX, MAINTENANCE_SERIES_MAX
from db.models import MaintenanceSeries, ThingMaintenance


def is_open(entry: ThingMaintenance) -> bool:
    """Nobody has done or skipped it yet."""

    return entry.done_on is None and entry.skipped_on is None


def state(entry: ThingMaintenance) -> str:
    if entry.done_on is not None:
        return "done"
    return "skipped" if entry.skipped_on is not None else "planned"


def entry_out(entry: ThingMaintenance) -> dict:
    return {
        "id": entry.id,
        "thing_id": entry.thing_id,
        "title": entry.title,
        "notes": entry.notes,
        "cost": entry.cost,
        "currency": entry.currency,
        "scheduled_on": entry.scheduled_on,
        "done_on": entry.done_on,
        "skipped_on": entry.skipped_on,
        "state": state(entry),
        "series_id": entry.series_id,
        "created_at": entry.created_at,
        "updated_at": entry.updated_at,
    }


def series_out(series: MaintenanceSeries, open_id: UUID | None) -> dict:
    return {
        "id": series.id,
        "thing_id": series.thing_id,
        "title": series.title,
        "notes": series.notes,
        "cost": series.cost,
        "currency": series.currency,
        "every": series.every,
        "unit": series.unit,
        "anchor": series.anchor,
        "starts_on": series.starts_on,
        "open_id": open_id,
        "created_at": series.created_at,
        "updated_at": series.updated_at,
    }


def ref(entry: ThingMaintenance) -> dict:
    """How the history names an entry."""

    return {"id": entry.id, "title": entry.title}


def listed_order(entries: list[ThingMaintenance]) -> list[ThingMaintenance]:
    """Planned ones first, the soonest day first and the undated after them;
    then the done and skipped ones, the latest day first. The newest entry
    first on a tie."""

    newest_first = sorted(entries, key=lambda entry: (entry.created_at, entry.id), reverse=True)
    planned = [entry for entry in newest_first if is_open(entry)]
    closed = [entry for entry in newest_first if not is_open(entry)]
    # Undated ones compare equal among themselves: never a None against a day.
    planned.sort(key=lambda entry: (entry.scheduled_on is None, entry.scheduled_on))
    closed.sort(key=lambda entry: entry.done_on or entry.skipped_on, reverse=True)
    return planned + closed


def spent(entries: list[ThingMaintenance], first: str) -> list[dict]:
    """What the done entries cost, per currency: ``first`` leads, then the
    currencies most entries are in."""

    totals: dict[str, list] = defaultdict(lambda: [Decimal(0), 0])
    for entry in entries:
        # A cost always has its currency (``ck_thing_maintenance_costed_currency``).
        if entry.done_on is not None and entry.cost is not None:
            totals[entry.currency][0] += entry.cost
            totals[entry.currency][1] += 1
    return spent_lines(((c, total, count) for c, (total, count) in totals.items()), first)


def spent_lines(totals: Iterable[tuple[str, Decimal, int]], first: str) -> list[dict]:
    """``(currency, total, entries)`` in the order ``spent`` gives them."""

    lines = [
        {"currency": currency, "total": Decimal(total).quantize(CENT), "entries": count}
        for currency, total, count in totals
    ]
    lines.sort(key=lambda line: (line["currency"] != first, -line["entries"], line["currency"]))
    return lines


async def entries_of(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID
) -> list[ThingMaintenance]:
    return list(
        (
            await db.execute(
                select(ThingMaintenance).where(
                    ThingMaintenance.workspace_id == workspace_id,
                    ThingMaintenance.thing_id == thing_id,
                )
            )
        ).scalars()
    )


async def series_of(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID
) -> list[MaintenanceSeries]:
    return list(
        (
            await db.execute(
                select(MaintenanceSeries)
                .where(
                    MaintenanceSeries.workspace_id == workspace_id,
                    MaintenanceSeries.thing_id == thing_id,
                )
                .order_by(MaintenanceSeries.created_at, MaintenanceSeries.id)
            )
        ).scalars()
    )


def open_ids(entries: list[ThingMaintenance]) -> dict[UUID, UUID]:
    """Each series' open occurrence among ``entries``."""

    return {entry.series_id: entry.id for entry in entries if entry.series_id and is_open(entry)}


async def owned_series(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, series_id: UUID
) -> MaintenanceSeries:
    """A series of this Thing in this workspace; anything else is a 404."""

    series = (
        await db.execute(
            select(MaintenanceSeries).where(
                MaintenanceSeries.id == series_id,
                MaintenanceSeries.workspace_id == workspace_id,
                MaintenanceSeries.thing_id == thing_id,
            )
        )
    ).scalar_one_or_none()
    if series is None:
        raise maintenance_series_not_found()
    return series


async def owned_entry(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, entry_id: UUID
) -> ThingMaintenance:
    """An entry of this Thing in this workspace; anything else is a 404."""

    entry = (
        await db.execute(
            select(ThingMaintenance).where(
                ThingMaintenance.id == entry_id,
                ThingMaintenance.workspace_id == workspace_id,
                ThingMaintenance.thing_id == thing_id,
            )
        )
    ).scalar_one_or_none()
    if entry is None:
        raise maintenance_not_found()
    return entry


async def list_maintenance(thing_id: UUID, workspace: OperationContext, db: AsyncSession) -> dict:
    workspace_id = workspace.workspace_id
    thing = await get_owned_thing(db, workspace_id, thing_id)
    entries = await entries_of(db, workspace_id, thing.id)
    opened = open_ids(entries)
    return {
        "items": [entry_out(entry) for entry in listed_order(entries)],
        "series": [
            series_out(series, opened.get(series.id))
            for series in await series_of(db, workspace_id, thing.id)
        ],
        "spent": spent(entries, await default_currency(db, workspace_id)),
        "limit": MAINTENANCE_MAX,
        "series_limit": MAINTENANCE_SERIES_MAX,
    }
