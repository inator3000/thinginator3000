"""A Thing's maintenance entries as its page lists them, and what they cost."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import maintenance_not_found
from app.application.settings.commands import default_currency
from app.application.things.queries import get_owned_thing
from app.application.things.value import CENT
from app.contracts.maintenance import MAINTENANCE_MAX
from db.models import ThingMaintenance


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
        "created_at": entry.created_at,
        "updated_at": entry.updated_at,
    }


def ref(entry: ThingMaintenance) -> dict:
    """How the history names an entry."""

    return {"id": entry.id, "title": entry.title}


def listed_order(entries: list[ThingMaintenance]) -> list[ThingMaintenance]:
    """Planned ones first, the soonest day first and the undated after them;
    then the done ones, the latest first. The newest entry first on a tie."""

    newest_first = sorted(entries, key=lambda entry: (entry.created_at, entry.id), reverse=True)
    planned = [entry for entry in newest_first if entry.done_on is None]
    done = [entry for entry in newest_first if entry.done_on is not None]
    # Undated ones compare equal among themselves: never a None against a day.
    planned.sort(key=lambda entry: (entry.scheduled_on is None, entry.scheduled_on))
    done.sort(key=lambda entry: entry.done_on, reverse=True)
    return planned + done


def spent(entries: list[ThingMaintenance], first: str) -> list[dict]:
    """What the done entries cost, per currency: ``first`` leads, then the
    currencies most entries are in."""

    totals: dict[str, list] = defaultdict(lambda: [Decimal(0), 0])
    for entry in entries:
        # A cost always has its currency (``ck_thing_maintenance_costed_currency``).
        if entry.done_on is not None and entry.cost is not None:
            totals[entry.currency][0] += entry.cost
            totals[entry.currency][1] += 1
    lines = [
        {"currency": currency, "total": total.quantize(CENT), "entries": count}
        for currency, (total, count) in totals.items()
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
    return {
        "items": [entry_out(entry) for entry in listed_order(entries)],
        "spent": spent(entries, await default_currency(db, workspace_id)),
        "limit": MAINTENANCE_MAX,
    }
