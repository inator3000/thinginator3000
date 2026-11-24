"""Rows of a Thing's history."""

from __future__ import annotations

from datetime import UTC, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.things import presenters
from db.models import ThingEvent, utc_now

# How long after a person's last quantity entry their next press still joins it.
QUANTITY_BURST = timedelta(minutes=2)


def event(
    workspace_id: UUID,
    thing_id: UUID,
    event_type: str,
    payload: dict,
    save_id: UUID | None = None,
) -> ThingEvent:
    return ThingEvent(
        workspace_id=workspace_id,
        thing_id=thing_id,
        event_type=event_type,
        payload=presenters.json_value(payload),
        save_id=save_id,
    )


def _quantity_only(entry: ThingEvent) -> bool:
    payload = entry.payload or {}
    return (
        entry.event_type == "updated"
        and payload.get("fields") == ["quantity"]
        and set(payload.get("changes") or {}) == {"quantity"}
        and "tags" not in payload
    )


async def carry_quantity(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, actor_id, to: int
) -> bool:
    """Carry the Thing's newest entry on to quantity ``to``, if it is the same
    person's quantity-only entry from the last couple of minutes and nothing
    else was recorded for the Thing since. Pressing − and + is one PATCH per
    press; History shows the run of presses as one entry, from the count before
    the first to the last one, and none when they come back to where they began.

    Call it with the Thing's row locked. False: write the change's own entry.
    """

    mine = (ThingEvent.workspace_id == workspace_id, ThingEvent.thing_id == thing_id)
    newest = (
        await db.execute(
            select(ThingEvent)
            .where(*mine)
            .order_by(ThingEvent.created_at.desc(), ThingEvent.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if newest is None or not _quantity_only(newest) or newest.created_by_id != actor_id:
        return False
    at = newest.created_at
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    now = utc_now()
    if now - at > QUANTITY_BURST:
        return False
    if newest.save_id is not None:
        # An entry that shares its save with others is deleted with them: left as it is.
        shared = await db.scalar(
            select(func.count())
            .select_from(ThingEvent)
            .where(*mine, ThingEvent.save_id == newest.save_id)
        )
        if shared != 1:
            return False

    start = newest.payload["changes"]["quantity"]["from"]
    if start == to:
        await db.delete(newest)
        return True
    newest.payload = {
        **newest.payload,
        "changes": {"quantity": {"from": start, "to": to}},
    }
    # The burst lasts while the presses keep coming; the entry reads as of the last.
    newest.created_at = now
    return True
