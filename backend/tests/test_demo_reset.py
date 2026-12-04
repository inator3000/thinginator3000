"""``python -m scripts.demo_reset``: a demo's data back to its seed, the same
every time; and never on an instance that is not a demo.

A public demo is reset to a seed dataset about hourly; the seed's devices come
from zigbee-herdsman-converters."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import DateTime, Uuid, func, select
from sqlalchemy.orm import aliased

from app import config
from db.base import Base
from db.models import (
    LabelTemplate,
    ListShare,
    MaintenanceRule,
    Tag,
    Thing,
    ThingClass,
    ThingClassLink,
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
        "classes": 16,
        "tags": 47,
        "lists": 6,
        "photos": 0,
    }
    assert await _count(Thing) == 454
    async with get_session()() as db:
        # The house holds the devices: a room is a Thing, with nothing bought.
        child = aliased(Thing)
        held = dict(
            (
                await db.execute(
                    select(Thing.name, func.count(child.id))
                    .join(child, child.parent_id == Thing.id)
                    .where(Thing.name.in_(("Kitchen", "Network cabinet")))
                    .where(Thing.purchase_shown.is_(False))
                    .group_by(Thing.name)
                )
            ).all()
        )
        # Why a gone device is gone: an ordinary class of the user's, Sold.
        sold = (
            await db.execute(
                select(Thing.status, func.count())
                .join(ThingClassLink, ThingClassLink.thing_id == Thing.id)
                .join(ThingClass, ThingClass.id == ThingClassLink.class_id)
                .where(ThingClass.name == "Sold")
                .group_by(Thing.status)
            )
        ).all()
    assert set(held) == {"Kitchen", "Network cabinet"} and min(held.values()) > 0
    assert sold == [("gone", 2)]
    assert await _count(Thing, Thing.status == "wanted") == 7
    assert await _count(Thing, Thing.status == "gone") == 7
    assert await _count(ThingClass, ThingClass.name == "Sensor") == 1
    # Only a real "is a kind of" extends a class: SSD → Storage.
    assert await _count(ThingClass, ThingClass.parent_id.is_not(None)) == 1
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


async def _signed_in() -> dict[str, str]:
    status, signed_in, _cookies = await app_request(
        "POST",
        "/api/auth/login",
        payload={"username": "demo", "password": "thinginator3000"},
        client_host=f"reset-{uuid4().hex[:8]}",
    )
    assert status == 200, signed_in
    return {"authorization": f"Bearer {signed_in['access_token']}"}


async def _search(headers: dict[str, str], q: str, limit: int = 200) -> dict:
    status, page, _cookies = await app_request(
        "GET", f"/api/things?{urlencode({'q': q, 'limit': limit})}", headers=headers
    )
    assert status == 200, page
    return page


@pytest.mark.asyncio
async def test_a_device_shows_its_kind_zigbee_and_batteries_as_blocks_of_their_own(
    database: None, demo_on: None
) -> None:
    await demo_reset.reset(now=NOW)
    headers = await _signed_in()
    page = await _search(headers, "class:radiator_valve", limit=1)
    status, valve, _cookies = await app_request(
        "GET", f"/api/things/{page['items'][0]['id']}", headers=headers
    )
    assert status == 200, valve
    blocks = {block["name"]: block for block in valve["applied_classes"]}
    assert set(blocks) == {"Radiator valve", "Zigbee device", "Battery powered"}
    fields = {name: {one["name"] for one in block["fields"]} for name, block in blocks.items()}
    assert fields["Radiator valve"] == {"Valve child lock", "Window detection"}
    assert {"IEEE address", "Firmware", "Power source"} <= fields["Zigbee device"]
    assert fields["Battery powered"] == {"Battery type", "Batteries", "Battery changed"}

    # A mains device carries no battery block.
    page = await _search(headers, "class:light", limit=1)
    status, light, _cookies = await app_request(
        "GET", f"/api/things/{page['items'][0]['id']}", headers=headers
    )
    assert status == 200, light
    assert {block["name"] for block in light["applied_classes"]} == {"Light", "Zigbee device"}

    # The one kind that is a kind of another: the server's SSD is Storage.
    storage = await _search(headers, "class:storage")
    assert [item["name"] for item in storage["items"]] == ["Server SSD"]


@pytest.mark.asyncio
async def test_the_battery_rule_and_list_find_battery_devices_of_every_kind(
    database: None, demo_on: None
) -> None:
    await demo_reset.reset(now=NOW)
    seed = json.loads(demo_reset.SEED_PATH.read_text(encoding="utf-8"))
    on_batteries = [thing for thing in seed["things"] if "battery" in thing.get("classes", [])]
    headers = await _signed_in()

    assert (await _search(headers, "class:battery_powered"))["total"] == len(on_batteries)
    status, rules, _cookies = await app_request("GET", "/api/maintenance/rules", headers=headers)
    assert status == 200, rules
    rule = next(one for one in rules["items"] if one["name"] == "Batteries older than 18 months")
    assert rule["matching"] > 0 and rule["due_name"] == "Battery changed", rule
    status, found, _cookies = await app_request(
        "GET", f"/api/maintenance/rules/{rule['id']}/things", headers=headers
    )
    assert status == 200, found
    kinds = Counter()
    for item in found["items"]:
        names = {one["name"] for one in item["thing"]["classes"]}
        assert "Battery powered" in names, item["thing"]["name"]
        kinds.update(names - {"Battery powered", "Zigbee device"})
    assert {"Sensor", "Remote"} <= set(kinds), kinds


@pytest.mark.asyncio
async def test_a_load_that_fails_leaves_the_account_closed(
    database: None, demo_on: None, tmp_path: Path
) -> None:
    seed = json.loads(demo_reset.SEED_PATH.read_text(encoding="utf-8"))
    sensor = next(thing for thing in seed["things"] if "sensor" in thing.get("classes", []))
    broken = {**sensor, "key": "broken", "fields": {"Batteries": "a handful"}}
    seed["things"] = [thing for thing in seed["things"] if not thing.get("classes")] + [broken]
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
