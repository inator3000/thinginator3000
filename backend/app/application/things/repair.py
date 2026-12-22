"""Values stored wrong before 1.0.1, put right: ``scripts.repair_values``.

Two kinds: purchases that still hold the pieces an old split moved away
(``repair_splits``), and fields that lag behind what they follow
(``repair_followers``). ``survey`` reads every workspace and says what is and
what should be; ``write`` does one workspace, in the caller's transaction,
under its tree lock, and only while the workspace's plan is the one that was
read (``WorkspacePlan.code``). Each Thing gets its History entries, as from any
change; what is not certain is listed and left alone.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.batches import batches
from app.application.classes import follow
from app.application.things import (
    auto_names,
    presenters,
    purchases,
    repair_followers,
    repair_splits,
    tree,
    value,
)
from app.application.things.history import event
from app.application.things.repair_followers import FollowLine
from app.application.things.repair_splits import SplitLine, SplitPlan
from db.models import Thing, ThingEvent, ThingPurchase, Workspace, utc_now

CAUGHT_UP = "caught_up"


class ChangedSince(Exception):
    """The workspace is not as it was when its plan was read."""


@dataclass
class WorkspacePlan:
    id: UUID
    name: str
    splits: SplitPlan
    fields: list[FollowLine]
    # What its owned Things cost, per currency: now, and once repaired.
    cost: dict[str, Decimal]
    cost_after: dict[str, Decimal]
    # Names the plan and what it was read from: another one, another code.
    code: str

    def certain_splits(self) -> list[SplitLine]:
        return [line for line in self.splits.lines if line.reason is None]

    def certain_fields(self, also: Collection[str] = ()) -> list[FollowLine]:
        return [line for line in self.fields if line.reason is None or line.key in also]

    def thing_ids(self) -> set[UUID]:
        return {line.thing.id for line in self.splits.lines} | {
            line.lag.thing.id for line in self.fields
        }


async def _cost(db: AsyncSession, workspace_id: UUID) -> dict[str, Decimal]:
    currency = value.cost_currency()
    rows = await db.execute(
        value.with_purchases(select(currency, func.sum(value.cost())).select_from(Thing))
        .where(Thing.workspace_id == workspace_id, value.owned(), value.costed())
        .group_by(currency)
    )
    return {code: Decimal(total).quantize(purchases.CENT) for code, total in rows}


def _taken(lines: list[SplitLine]) -> dict[str, Decimal]:
    taken: dict[str, Decimal] = {}
    for line in lines:
        for row in line.rows if line.thing.status == "owned" else ():
            if row.total is not None:
                taken[row.currency] = taken.get(row.currency, Decimal(0)) + (
                    Decimal(row.total) - row.new_total
                )
    return taken


async def _code(
    db: AsyncSession, workspace_id: UUID, splits: SplitPlan, fields: list[FollowLine]
) -> str:
    """A digest of the plan's lines and of each Thing in them as it stands:
    its last change, its purchases, its last History entry."""

    things = {line.thing.id: line.thing for line in splits.lines}
    things |= {line.lag.thing.id: line.lag.thing for line in fields}
    ids = sorted(things)
    marks = await purchases.marks(db, workspace_id, ids)
    entries: dict[UUID, list[str]] = {thing_id: [] for thing_id in ids}
    for batch in batches(ids):
        for thing_id, entry_id in await db.execute(
            select(ThingEvent.thing_id, ThingEvent.id)
            .where(ThingEvent.workspace_id == workspace_id, ThingEvent.thing_id.in_(batch))
            .order_by(ThingEvent.id)
        ):
            entries[thing_id].append(str(entry_id))
    plan = {
        "things": [
            [
                str(thing_id),
                purchases.stamp(things[thing_id].updated_at).isoformat(),
                marks[thing_id],
                entries[thing_id],
            ]
            for thing_id in ids
        ],
        "splits": sorted(
            [
                str(line.thing.id),
                line.reason or "",
                [[str(row.id), row.new_quantity, str(row.new_total)] for row in line.rows],
            ]
            for line in splits.lines
        ),
        "fields": sorted(
            [
                line.key,
                line.reason or "",
                line.lag.old.text if line.lag.old else "",
                line.lag.new.text if line.lag.new else "",
            ]
            for line in fields
        ),
    }
    return hashlib.sha256(json.dumps(plan).encode()).hexdigest()[:16]


async def survey(db: AsyncSession, only: UUID | None = None) -> list[WorkspacePlan]:
    """Every workspace's plan, or that of ``only``; nothing is written. The
    splits are read in all of them either way (``repair_splits.plan``)."""

    names = {
        workspace_id: name
        for workspace_id, name in await db.execute(
            select(Workspace.id, Workspace.name).order_by(Workspace.created_at, Workspace.id)
        )
    }
    splits = await repair_splits.plan(db, list(names))
    plans = []
    for workspace_id, name in names.items():
        if only is not None and workspace_id != only:
            continue
        found = splits[workspace_id]
        fields = await repair_followers.plan(db, workspace_id)
        cost = await _cost(db, workspace_id)
        taken = _taken([line for line in found.lines if line.reason is None])
        plans.append(
            WorkspacePlan(
                id=workspace_id,
                name=name,
                splits=found,
                fields=fields,
                cost=cost,
                cost_after={
                    code: total - taken.get(code, Decimal(0)) for code, total in cost.items()
                },
                code=await _code(db, workspace_id, found, fields),
            )
        )
    return plans


async def write(db: AsyncSession, plan: WorkspacePlan, also: Collection[str] = ()) -> None:
    """Write ``plan``'s certain lines, and the fields ``also`` names. The
    caller's transaction is this workspace's alone."""

    await tree.lock_tree(db, plan.id)
    # A Thing's own form takes its row, not the tree's lock.
    for batch in batches(sorted(plan.thing_ids())):
        await db.execute(
            select(Thing.id)
            .where(Thing.workspace_id == plan.id, Thing.id.in_(batch))
            .order_by(Thing.id)
            .with_for_update()
        )
    [now] = await survey(db, only=plan.id)
    if now.code != plan.code:
        raise ChangedSince
    for line in now.certain_splits():
        await _write_split(db, line)
    await db.flush()

    left = {line.key for line in now.fields} - {line.key for line in now.certain_fields(also)}
    changed = {line.thing.id for line in now.certain_splits()} | {
        line.lag.thing.id for line in now.certain_fields(also)
    }
    if not changed:
        return
    # Read again: a repaired purchase may move the price of one by a cent.
    lags = [
        lag
        for lag in await follow.lagging(db, plan.id, changed)
        if FollowLine(lag, None).key not in left
    ]
    for thing_id, changes in (await follow.catch_up(db, plan.id, lags)).items():
        db.add(
            event(plan.id, thing_id, "fields_changed", {"changes": changes, "reason": CAUGHT_UP})
        )
    for lag in lags:
        lag.thing.updated_at = utc_now()
    await db.flush()
    await auto_names.refresh(db, plan.id, changed)


async def _write_split(db: AsyncSession, line: SplitLine) -> None:
    held = {
        row.id: row
        for row in (
            await db.execute(
                select(ThingPurchase).where(
                    ThingPurchase.workspace_id == line.thing.workspace_id,
                    ThingPurchase.thing_id == line.thing.id,
                )
            )
        ).scalars()
    }
    for repaired in line.rows:
        if repaired.new_quantity == repaired.quantity:
            continue
        row = held[repaired.id]
        row.quantity, row.total = repaired.new_quantity, repaired.new_total
        changes = {"quantity": {"from": repaired.quantity, "to": repaired.new_quantity}}
        if repaired.total != repaired.new_total:
            changes["total"] = {"from": repaired.total, "to": repaired.new_total}
        db.add(
            event(
                line.thing.workspace_id,
                line.thing.id,
                "purchase_updated",
                {
                    "purchase": purchases.ref(row),
                    "changes": changes,
                    "reason": repair_splits.REASON,
                    "splits": [str(part.split_id) for part in line.parts],
                },
            )
        )
        if row.shown:
            purchases.show(line.thing, row)
    line.thing.updated_at = utc_now()


def in_words(plan: WorkspacePlan) -> dict:
    """The plan as ``--json`` writes it."""

    def thing(row: Thing) -> dict:
        return {"id": row.id, "name": row.name, "asset_id": row.asset_id, "quantity": row.quantity}

    def split(line: SplitLine) -> dict:
        return {
            "thing": thing(line.thing),
            "reason": line.reason,
            "parts": [
                {
                    "id": part.thing_id,
                    "name": part.name,
                    "asset_id": part.asset_id,
                    "count": part.count,
                    "split_at": part.at,
                    "recorded": part.total,
                    "currency": part.currency,
                }
                for part in line.parts
            ],
            "purchases": [
                {
                    "id": row.id,
                    "currency": row.currency,
                    "is": {"quantity": row.quantity, "total": row.total},
                    "will_be": {"quantity": row.new_quantity, "total": row.new_total},
                }
                for row in line.rows
            ],
        }

    def lagging(line: FollowLine) -> dict:
        lag = line.lag
        return {
            "key": line.key,
            "thing": thing(lag.thing),
            "class": lag.cls.name,
            "field": lag.item.name,
            "follows": (
                f"{lag.source_class.name} → {lag.source_item.name}"
                if lag.source_item is not None
                else follow.source_name_of_column(lag.item.follows_column)
                if lag.item.follows_column is not None
                else None
            ),
            "reason": line.reason,
            "is": lag.old.text if lag.old else None,
            "will_be": lag.new.text if lag.new else None,
        }

    return presenters.json_value(
        {
            "id": plan.id,
            "name": plan.name,
            "code": plan.code,
            "cost": {
                code: {"is": total, "will_be": plan.cost_after[code]}
                for code, total in sorted(plan.cost.items())
            },
            "splits": [split(line) for line in plan.splits.lines],
            "fields": [lagging(line) for line in plan.fields],
            "right": plan.splits.right,
            "corrected_by_hand": plan.splits.by_hand,
        }
    )
