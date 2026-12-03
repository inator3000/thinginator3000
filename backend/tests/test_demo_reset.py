"""``python -m scripts.demo_reset``: a demo's data back to its seed, the same
every time; and never on an instance that is not a demo.

Misaka 2026-12-03 (release 1.0.0): a public demo reset to a seed dataset about
hourly, the seed's devices from zigbee-herdsman-converters."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import DateTime, Uuid, func, select

from app import config
from db.base import Base
from db.models import (
    LabelTemplate,
    ListShare,
    MaintenanceRule,
    Tag,
    Thing,
    ThingClass,
    ThingList,
    ThingMaintenance,
    User,
)
from db.session import get_engine, get_session
from scripts import demo_reset
from tests.app_http import app_request
from tests.invites_support import admins_invite

NOW = datetime(2026, 12, 12, 9, 30, tzinfo=UTC)
# Random by design: each session's and share's secret, each password's salt.
SECRET_COLUMNS = re.compile(r"token|hash|secret|key|nonce")
# The reset dates these from its own ``now``; every other table's times are
# when the reset ran, which no two resets share.
DATED_TABLES = {"things", "thing_events"}
UUID_TEXT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@pytest_asyncio.fixture
async def database() -> AsyncIterator[None]:
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


@pytest.fixture
def demo_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "THING_DEMO", True)


async def _someones_thing() -> None:
    """A real account with a Thing of its own, made with the demo off."""
    async with get_session()() as db:
        invite = await admins_invite(db)
    status, registered, _cookies = await app_request(
        "POST",
        "/api/auth/register",
        payload={
            "username": f"owner-{uuid4().hex[:8]}",
            "password": "owner-password",
            "invite_code": invite,
        },
        # A client of its own: the kit limits registrations per client.
        client_host=f"reset-{uuid4().hex[:8]}",
    )
    assert status == 200, registered
    headers = {"authorization": f"Bearer {registered['access_token']}"}
    status, thing, _cookies = await app_request(
        "POST", "/api/things", payload={"name": "Grandma's clock"}, headers=headers
    )
    assert status in (200, 201), thing


async def _count(model, *where) -> int:
    async with get_session()() as db:
        return await db.scalar(select(func.count()).select_from(model).where(*where))


async def _snapshot() -> dict[str, list]:
    """Every row of every table, without what is random by design (row ids,
    secrets), sorted: two equal snapshots hold the same data."""
    out: dict[str, list] = {}
    async with get_session()() as db:
        for table in Base.metadata.sorted_tables:
            columns = [
                column
                for column in table.columns
                if not isinstance(column.type, Uuid)
                and not SECRET_COLUMNS.search(column.name)
                and (table.name in DATED_TABLES or not isinstance(column.type, DateTime))
            ]
            if not columns:
                continue
            rows = (await db.execute(select(*columns))).all()
            out[table.name] = sorted(UUID_TEXT.sub("<id>", repr(tuple(row))) for row in rows)
    return out


@pytest.mark.asyncio
async def test_without_demo_mode_the_reset_refuses_and_changes_nothing(database: None) -> None:
    await _someones_thing()
    before = await _snapshot()
    with pytest.raises(demo_reset.DemoResetRefused, match="THING_DEMO is not 1"):
        await demo_reset.reset(now=NOW)
    assert await _snapshot() == before
    assert await _count(Thing, Thing.name == "Grandma's clock") == 1


def test_the_command_says_no_and_exits_2_without_demo_mode(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert demo_reset.main() == 2
    assert "demo reset refused: THING_DEMO is not 1" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_a_database_with_real_accounts_is_refused_even_in_demo_mode(database: None) -> None:
    await _someones_thing()
    before = await _snapshot()
    config.THING_DEMO = True
    try:
        with pytest.raises(demo_reset.DemoResetRefused, match=r"account\(s\) besides .demo."):
            await demo_reset.reset(now=NOW)
    finally:
        config.THING_DEMO = False
    assert await _snapshot() == before


@pytest.mark.asyncio
async def test_the_seed_loads_signs_in_and_resets_to_the_same_data(
    database: None, demo_on: None
) -> None:
    counts = await demo_reset.reset(now=NOW)
    assert counts == {
        "things": 454,
        "places": 26,
        "classes": 14,
        "tags": 47,
        "lists": 6,
        "photos": 0,
    }
    assert await _count(Thing) == 454
    assert await _count(Thing, Thing.is_place.is_(True)) == 26
    assert await _count(Thing, Thing.status == "wanted") == 7
    assert await _count(Thing, Thing.status == "gone") == 7
    assert await _count(ThingClass, ThingClass.name == "Sensor") == 1
    assert await _count(ThingClass, ThingClass.parent_id.is_not(None)) == 11
    assert await _count(Tag) == 47
    assert await _count(ThingList) == 6
    assert await _count(ListShare) == 1
    assert await _count(MaintenanceRule) == 2
    assert await _count(MaintenanceRule, MaintenanceRule.muted.is_(True)) == 1
    assert await _count(LabelTemplate) == 2
    # Batteries changed before (history), overdue and due soon.
    assert await _count(ThingMaintenance, ThingMaintenance.done_on.is_not(None)) > 100
    assert await _count(ThingMaintenance, ThingMaintenance.scheduled_on < NOW.date()) > 0
    async with get_session()() as db:
        done = (
            await db.execute(
                select(ThingMaintenance.done_on, Thing.purchased_at, Thing.name)
                .join(Thing, Thing.id == ThingMaintenance.thing_id)
                .where(ThingMaintenance.done_on.is_not(None))
            )
        ).all()
    misdated = [
        row
        for row in done
        if row.done_on > NOW.date() or row.done_on < (row.purchased_at or row.done_on)
    ]
    assert not misdated, "every change done after the Thing was bought and by today"
    async with get_session()() as db:
        assert list(await db.scalars(select(User.username))) == ["demo"]
        makers = Counter(await db.scalars(select(Thing.manufacturer)))
    assert len(makers) > 50, "many vendors"
    first = await _snapshot()

    status, signed_in, _cookies = await app_request(
        "POST", "/api/auth/login", payload={"username": "demo", "password": "thinginator3000"}
    )
    assert status == 200, signed_in
    headers = {"authorization": f"Bearer {signed_in['access_token']}"}
    status, page, _cookies = await app_request(
        "GET", "/api/things?q=class:light&limit=5", headers=headers
    )
    assert status == 200 and len(page["items"]) == 5, page

    assert await demo_reset.reset(now=NOW) == counts
    assert await _snapshot() == first, "a second reset gives the very same data"


@pytest.mark.asyncio
async def test_a_load_that_fails_leaves_the_account_closed(
    database: None, demo_on: None, tmp_path: Path
) -> None:
    seed = json.loads(demo_reset.SEED_PATH.read_text(encoding="utf-8"))
    sensor = next(thing for thing in seed["things"] if thing.get("class") == "sensor")
    broken = {**sensor, "key": "broken", "fields": {"Batteries": "a handful"}}
    seed["things"] = [thing for thing in seed["things"] if thing.get("is_place")] + [broken]
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(seed), encoding="utf-8")

    with pytest.raises(RuntimeError, match="POST /api/things: 422"):
        await demo_reset.reset(path, now=NOW)
    status, body, _cookies = await app_request(
        "POST",
        "/api/auth/login",
        payload={"username": "demo", "password": "thinginator3000"},
        client_host=f"reset-{uuid4().hex[:8]}",
    )
    assert status == 401, body
