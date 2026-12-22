"""What a bulk edit keeps for its undo lasts 24 hours: a day later the undo
says so, a background job deletes the row, and the Things' History stays."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update

from app import main
from app.application.things import bulk_edit
from db.models import ThingBulkEdit, ThingEvent, utc_now
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _edited(person, thing: dict, model: str) -> str:
    applied = await person.ok(
        "POST", "/api/things:bulk-edit", {"ids": [thing["id"]], "edit": {"set": {"model": model}}}
    )
    return applied["edit_id"]


async def _aged(database, edit_id: str, by: timedelta) -> str:
    """The edit as if it was made ``by`` earlier: its row and the time in its id."""

    old = UUID(edit_id)
    earlier = UUID(int=old.int - (int(by.total_seconds() * 1000) << 80))
    async with database.session_factory() as db, db.begin():
        await db.execute(
            update(ThingBulkEdit)
            .where(ThingBulkEdit.id == old)
            .values(id=earlier, created_at=utc_now() - by)
            .execution_options(synchronize_session=False)
        )
    return str(earlier)


async def _kept(database) -> set[str]:
    async with database.session_factory() as db:
        return {str(row) for row in (await db.execute(select(ThingBulkEdit.id))).scalars()}


async def _undo(person, edit_id: str) -> tuple[int, dict]:
    status, body, _ = await person.call("POST", f"/api/things:bulk-edit/{edit_id}/undo")
    return status, body


async def _model(person, thing: dict) -> str | None:
    return (await person.ok("GET", f"/api/things/{thing['id']}"))["model"]


async def test_an_edit_is_undone_for_a_day_and_then_said_to_be_too_old(api_database) -> None:
    alice = await member(api_database, "alice")
    fresh, stale = await alice.thing("Fresh"), await alice.thing("Stale")
    in_time = await _aged(
        api_database, await _edited(alice, fresh, "M1"), timedelta(hours=23, minutes=55)
    )
    late = await _aged(
        api_database, await _edited(alice, stale, "M1"), timedelta(hours=24, minutes=5)
    )

    # Before the job came by, and after it deleted the row: the same answer.
    for pruned in (0, 1):
        status, body = await _undo(alice, late)
        assert (status, body["detail"]["code"]) == (409, "thing.bulk_edit_too_old"), body
        assert "24 hours" in body["detail"]["message"]
        assert await bulk_edit.prune(api_database.session_factory) == 1 - pruned
    assert await _kept(api_database) == {in_time}

    async with api_database.session_factory() as db:
        kinds = (
            await db.execute(
                select(ThingEvent.event_type).where(ThingEvent.thing_id == UUID(stale["id"]))
            )
        ).scalars()
        assert "updated" in set(kinds)
    assert await _model(alice, stale) == "M1"

    status, body = await _undo(alice, in_time)
    assert (status, body) == (200, {"restored": 1, "gone": 0})
    assert await _model(alice, fresh) is None


async def test_an_unknown_edit_is_not_called_too_old(api_database) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    mine = await _edited(alice, await alice.thing("Mine"), "M1")
    for unknown in (mine, str(uuid4())):
        status, body = await _undo(bob, unknown)
        assert (status, body["detail"]["code"]) == (404, "thing.bulk_edit_not_found")


async def test_old_edits_go_a_batch_at_a_time(api_database, monkeypatch) -> None:
    monkeypatch.setattr(bulk_edit, "PRUNE_BATCH", 2)
    alice = await member(api_database, "alice")
    thing = await alice.thing("Fan")
    for model in ("M1", "M2", "M3"):
        await _aged(api_database, await _edited(alice, thing, model), timedelta(days=3))
    new = await _edited(alice, thing, "M4")
    assert [await bulk_edit.prune(api_database.session_factory) for _ in range(3)] == [2, 1, 0]
    assert await _kept(api_database) == {new}


async def test_the_running_app_deletes_old_edits_by_itself(api_database, monkeypatch) -> None:
    async def stays_open() -> None:
        """The app's own pool is the whole run's: other tests use it after this one."""

    monkeypatch.setattr(main, "get_session", lambda: api_database.session_factory)
    monkeypatch.setattr(main, "dispose_database", stays_open)
    alice = await member(api_database, "alice")
    thing = await alice.thing("Fan")
    await _aged(api_database, await _edited(alice, thing, "M1"), timedelta(days=40))
    new = await _edited(alice, thing, "M2")

    async with main.lifespan(main.app), asyncio.timeout(20):
        while await _kept(api_database) != {new}:
            await asyncio.sleep(0.05)
