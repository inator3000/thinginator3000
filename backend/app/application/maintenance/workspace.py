"""The workspace's maintenance across its Things: what is coming (the
`/maintenance` page's Upcoming, the nav badge) and what was done or skipped
(its History, with what that cost).

Upcoming is the open entries of owned Things, the soonest day first (so the
overdue ones lead) and the undated last. History is the done and skipped
entries of any Thing, the latest day first.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from inator_backend_kit.context import OperationContext
from inator_backend_kit.pagination import CursorCodec, apply_keyset
from sqlalchemy import func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.errors import thing_not_found
from app.application.maintenance import due as due_rules
from app.application.maintenance import rules
from app.application.maintenance.queries import entry_out, series_out, spent_lines
from app.application.settings.commands import default_currency
from app.application.thing_query.today import search_today
from app.application.things import presenters, tree
from app.application.things.tags import tagged_things
from app.contracts.things import ThingStatus
from db.models import MaintenanceSeries, Thing, ThingMaintenance, name_key

View = Literal["upcoming", "history"]
Due = Literal["overdue", "7", "30", "90", "all"]
# An undated open entry sorts after every day a date holds.
UNDATED = date(9999, 12, 31)
# Days ahead that count as due soon on the badge's summary.
DUE_SOON_DAYS = 7

UPCOMING_CURSOR = CursorCodec(
    namespace="thinginator.maintenance-upcoming", sort="due_asc", key_types=(date, UUID)
)
HISTORY_CURSOR = CursorCodec(
    namespace="thinginator.maintenance-history", sort="closed_desc", key_types=(date, UUID)
)


def reader_today(today: date | None) -> date:
    """The reader's calendar day, within a day of the server's UTC one (as the
    dashboard reads it)."""

    utc_today = datetime.now(UTC).date()
    return min(
        max(today or utc_today, utc_today - timedelta(days=1)), utc_today + timedelta(days=1)
    )


_OPEN = due_rules.OPEN


def _joined(workspace_id: UUID):
    return (
        select(ThingMaintenance, Thing)
        .join(
            Thing,
            (Thing.id == ThingMaintenance.thing_id)
            & (Thing.workspace_id == ThingMaintenance.workspace_id),
        )
        .where(ThingMaintenance.workspace_id == workspace_id)
    )


async def list_workspace(
    workspace: OperationContext,
    db: AsyncSession,
    *,
    view: View,
    due: Due,
    q: str | None,
    place_id: UUID | None,
    tag: str | None,
    repeating: bool | None,
    from_: date | None,
    to: date | None,
    today: date | None,
    cursor: str | None,
    limit: int,
) -> dict:
    workspace_id = workspace.workspace_id
    day = reader_today(today)
    statement = unfiltered = _joined(workspace_id)
    if view == "upcoming":
        statement = statement.where(*_OPEN, Thing.status == ThingStatus.OWNED.value)
        unfiltered = statement
        if due == "overdue":
            statement = statement.where(due_rules.overdue_on(day))
        elif due != "all":
            ahead = day + timedelta(days=int(due))
            statement = statement.where(ThingMaintenance.scheduled_on <= ahead)
        key = func.coalesce(
            ThingMaintenance.scheduled_on,
            literal(UNDATED, type_=ThingMaintenance.scheduled_on.type),
        )
        codec, direction = UPCOMING_CURSOR, "asc"
    else:
        closed_on = func.coalesce(ThingMaintenance.done_on, ThingMaintenance.skipped_on)
        statement = statement.where(
            or_(ThingMaintenance.done_on.is_not(None), ThingMaintenance.skipped_on.is_not(None))
        )
        if from_ is not None:
            statement = statement.where(closed_on >= from_)
        if to is not None:
            statement = statement.where(closed_on <= to)
        key = closed_on
        codec, direction = HISTORY_CURSOR, "desc"
    statement = await _filtered(db, workspace_id, statement, q, place_id, tag, repeating)
    # Each view has a cursor of its own (its codec's namespace).
    query = {
        "due": due if view == "upcoming" else None,
        "q": q,
        "place_id": str(place_id) if place_id else None,
        "tag": tag,
        "repeating": repeating,
        "from": from_.isoformat() if from_ else None,
        "to": to.isoformat() if to else None,
    }
    rows = list(
        await db.execute(
            apply_keyset(
                statement.options(selectinload(Thing.tags)),
                columns=(key, ThingMaintenance.id),
                values=codec.decode(cursor, query=query) if cursor else None,
                page_size=limit,
                direction=direction,
            )
        )
    )
    page = rows[:limit]
    has_more = len(rows) > limit
    summaries = {
        summary["id"]: summary
        for summary in await presenters.summaries(
            db, workspace_id, list({thing.id: thing for _entry, thing in page}.values())
        )
    }
    series = await _series_of(db, workspace_id, {e.series_id for e, _t in page if e.series_id})
    next_cursor = None
    if has_more and page:
        last = page[-1][0]
        last_key = (
            (last.scheduled_on or UNDATED)
            if view == "upcoming"
            else (last.done_on or last.skipped_on)
        )
        next_cursor = codec.encode(last_key, UUID(str(last.id)), query=query)
    result = {
        "items": [
            entry_out(entry)
            | {
                "thing": summaries[thing.id],
                "days_left": (entry.scheduled_on - day).days
                if view == "upcoming" and entry.scheduled_on is not None
                else None,
                "series": series.get(entry.series_id) if entry.series_id else None,
            }
            for entry, thing in page
        ],
        "next_cursor": next_cursor,
        "has_more": has_more,
        "spent": None,
        "scheduled": None,
    }
    if view == "upcoming" and cursor is None:
        # The page header's "3 scheduled · 1 overdue", once, with the first page:
        # counted in the database, however many pages the list runs to.
        matching, overdue = (
            await db.execute(
                statement.with_only_columns(
                    func.count(), func.count().filter(due_rules.overdue_on(day))
                )
            )
        ).one()
        narrowed = (
            due != "all"
            or bool(q and q.strip())
            or place_id is not None
            or bool(tag and tag.strip())
            or repeating is not None
        )
        total = (
            await db.scalar(unfiltered.with_only_columns(func.count())) if narrowed else matching
        )
        result["scheduled"] = {"matching": matching, "overdue": overdue, "total": total}
    if view == "history" and cursor is None:
        # What the whole filtered history cost, once, with its first page:
        # summed in the database, however long the history grows.
        totals = await db.execute(
            statement.with_only_columns(
                ThingMaintenance.currency,
                func.sum(ThingMaintenance.cost),
                func.count(),
            )
            .where(ThingMaintenance.done_on.is_not(None), ThingMaintenance.cost.is_not(None))
            .group_by(ThingMaintenance.currency)
        )
        result["spent"] = spent_lines(list(totals), await default_currency(db, workspace_id))
    return result


async def _series_of(db: AsyncSession, workspace_id: UUID, ids: set[UUID]) -> dict[UUID, dict]:
    """The series of a page's rows, each with its open entry."""

    if not ids:
        return {}
    rows = await db.scalars(
        select(MaintenanceSeries).where(
            MaintenanceSeries.workspace_id == workspace_id, MaintenanceSeries.id.in_(ids)
        )
    )
    # A result has keys() of its own: dict() would read it as a mapping.
    open_ids = {
        series_id: entry_id
        for series_id, entry_id in await db.execute(
            select(ThingMaintenance.series_id, ThingMaintenance.id).where(
                ThingMaintenance.workspace_id == workspace_id,
                ThingMaintenance.series_id.in_(ids),
                *_OPEN,
            )
        )
    }
    return {row.id: series_out(row, open_ids.get(row.id)) for row in rows}


async def _filtered(db, workspace_id, statement, q, place_id, tag, repeating):
    if q and q.strip():
        needle = name_key(q)
        statement = statement.where(
            or_(
                Thing.name_key.contains(needle, autoescape=True),
                func.lower(ThingMaintenance.title).contains(q.strip().lower(), autoescape=True),
            )
        )
    if place_id is not None:
        place = await db.scalar(
            select(Thing.id).where(Thing.workspace_id == workspace_id, Thing.id == place_id)
        )
        if place is None:
            raise thing_not_found()
        below = tree.descendants_cte(workspace_id, [place_id])
        statement = statement.where(or_(Thing.id == place_id, Thing.id.in_(select(below.c.id))))
    if tag and tag.strip():
        # The tag's Things and those of every tag below it.
        statement = statement.where(Thing.id.in_(tagged_things(workspace_id, [name_key(tag)])))
    if repeating is not None:
        statement = statement.where(
            ThingMaintenance.series_id.is_not(None)
            if repeating
            else ThingMaintenance.series_id.is_(None)
        )
    return statement


async def summary(workspace: OperationContext, db: AsyncSession, today: date | None) -> dict:
    """How many open entries of owned Things are overdue, and how many are due
    within the next week (today included); and how many Things the unmuted
    rules find besides those overdue, and how many of the unmuted rules can no
    longer be read (``rules.badge``)."""

    day = reader_today(today)
    base = _joined(workspace.workspace_id).where(*_OPEN, Thing.status == ThingStatus.OWNED.value)
    overdue, due_soon = (
        await db.execute(
            base.with_only_columns(
                func.count().filter(due_rules.overdue_on(day)),
                func.count().filter(
                    ThingMaintenance.scheduled_on >= day,
                    ThingMaintenance.scheduled_on <= day + timedelta(days=DUE_SOON_DAYS),
                ),
            )
        )
    ).one()
    # The rules read on the account's day, as the Rules tab and the digest do.
    found, unreadable = await rule_badge(db, workspace.workspace_id, day, await search_today(db))
    return {
        "overdue": overdue,
        "due_soon": due_soon,
        "rule_things": len(found),
        "rules_unreadable": unreadable,
        "today": day,
    }


async def rule_badge(
    db: AsyncSession, workspace_id: UUID, day: date, rules_day: date
) -> tuple[set[UUID], int]:
    """The Things the Rules badge counts, and the digest with it: what the
    unmuted rules find on ``rules_day`` (``rules.badge``), less the
    owned Things with an entry overdue on ``day``, which are in the overdue
    figure already however many rules find them; and how many of those rules
    can no longer be read."""

    late = set(
        (
            await db.execute(
                _joined(workspace_id)
                .where(*_OPEN, Thing.status == ThingStatus.OWNED.value)
                .with_only_columns(ThingMaintenance.thing_id)
                .where(due_rules.overdue_on(day))
                .distinct()
            )
        ).scalars()
    )
    found, unreadable = await rules.badge(db, workspace_id, rules_day)
    return found - late, unreadable
