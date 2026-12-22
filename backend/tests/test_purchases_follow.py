"""Class fields that follow Purchase & warranty (Price, Bought from, Bought on)
take what a purchase writes there: recorded with Buy more, corrected or
removed, as they take what the Thing's own form writes.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; the races on PostgreSQL alone.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url

from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _asset(person, **more) -> dict:
    return await person.ok(
        "POST",
        "/api/classes",
        {
            "name": "Asset",
            "fields": [
                {"name": "Cost", "type": "number", "follows": {"column": "price"}},
                {"name": "Seller", "type": "text", "follows": {"column": "vendor"}},
                {"name": "Since", "type": "date", "follows": {"column": "purchased_at"}},
                {"name": "Stock", "type": "number", "follows": {"column": "quantity"}},
            ],
            **more,
        },
    )


async def _read(person, thing: dict) -> tuple[dict, dict]:
    now = await person.ok("GET", f"/api/things/{thing['id']}")
    [asset] = [cls for cls in now["applied_classes"] if cls["name"] == "Asset"]
    return now, {field["name"]: field["value"] for field in asset["fields"]}


async def _found(person, query: str) -> list[str]:
    return [item["name"] for item in (await person.ok("GET", "/api/things", q=query))["items"]]


async def test_a_purchase_recorded_changed_and_removed_reaches_the_fields_that_follow_it(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    asset = await _asset(alice)
    drill = await alice.thing(
        "Drill",
        class_ids=[asset["id"]],
        price="12.00",
        currency="EUR",
        vendor="Bauhaus",
        purchased_at="2026-01-01",
    )
    purchases = f"/api/things/{drill['id']}/purchases"
    assert (await _read(alice, drill))[1] == {
        "Cost": "12",
        "Seller": "Bauhaus",
        "Since": "2026-01-01",
        "Stock": "1",
    }

    bought = await alice.ok(
        "POST",
        purchases,
        {"quantity": 2, "total": "40.00", "vendor": "Amazon", "purchased_at": "2026-06-01"},
    )
    assert (await _read(alice, drill))[1] == {
        "Cost": "20",
        "Seller": "Amazon",
        "Since": "2026-06-01",
        "Stock": "3",
    }
    assert await _found(alice, "asset.cost=20") == ["Drill"]

    await alice.ok("PATCH", f"{purchases}/{bought['purchase']['id']}", {"total": "50.00"})
    assert (await _read(alice, drill))[1]["Cost"] == "25"
    assert await _found(alice, "asset.cost=25") == ["Drill"]

    await alice.ok("DELETE", f"{purchases}/{bought['purchase']['id']}")
    assert (await _read(alice, drill))[1] == {
        "Cost": "12",
        "Seller": "Bauhaus",
        "Since": "2026-01-01",
        "Stock": "3",
    }

    # Each is in the Thing's History, as any change of a field.
    events = (await alice.ok("GET", f"/api/things/{drill['id']}/events"))["items"]
    costs = [
        (change["from"], change["to"])
        for entry in events
        if entry["event_type"] == "fields_changed"
        for change in entry["payload"]["changes"]
        if change["field"] == "Cost"
    ]
    assert costs[:3] == [("25", "12"), ("20", "25"), ("12", "20")]


async def test_a_field_changed_by_hand_keeps_its_value_when_more_is_bought(api_database) -> None:
    alice = await member(api_database, "alice")
    asset = await _asset(alice)
    cost = asset["fields"][0]["id"]
    drill = await alice.thing("Drill", class_ids=[asset["id"]], price="12.00", currency="EUR")
    await alice.ok(
        "PATCH",
        f"/api/things/{drill['id']}",
        {"field_values": [{"field_id": cost, "value": "7"}]},
    )

    await alice.ok("POST", f"/api/things/{drill['id']}/purchases", {"total": "20.00"})

    assert (await _read(alice, drill))[1]["Cost"] == "7"


async def test_a_purchase_renames_a_thing_named_by_a_field_that_follows_it(api_database) -> None:
    alice = await member(api_database, "alice")
    asset = await _asset(alice, name_template="{class} from {Seller}")
    drill = await alice.thing(None, class_ids=[asset["id"]], vendor="Bauhaus")
    assert drill["name"] == "Asset from Bauhaus"

    await alice.ok(
        "POST",
        f"/api/things/{drill['id']}/purchases",
        {"vendor": "Amazon", "purchased_at": "2026-06-01"},
    )

    assert (await _read(alice, drill))[0]["name"] == "Asset from Amazon"


async def test_purchases_and_edits_at_once_leave_the_fields_with_their_source_on_postgresql(
    postgres_schema_database: str,
) -> None:
    """Purchases, a save of the Thing and a bulk edit of it at the same moment:
    none fails, and whichever came last, each field holds what its source
    does."""

    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        asset = await _asset(alice)
        for n in range(8):
            drill = await alice.thing(
                f"Drill {n}", class_ids=[asset["id"]], price="1.00", currency="EUR"
            )
            path = f"/api/things/{drill['id']}"
            [first] = (await alice.ok("GET", f"{path}/purchases"))["items"]
            answers = await asyncio.gather(
                alice.call(
                    "POST", f"{path}/purchases", {"total": "20.00", "purchased_at": "2026-06-01"}
                ),
                alice.call("PATCH", path, {"price": "30.00", "vendor": "Hand"}),
                alice.call("PATCH", f"{path}/purchases/{first['id']}", {"total": "40.00"}),
                alice.call(
                    "POST",
                    "/api/things:bulk-edit",
                    {"ids": [drill["id"]], "edit": {"set": {"vendor": "Bulk"}}},
                ),
                alice.call("DELETE", f"{path}/purchases/{first['id']}"),
            )
            statuses = [status for status, _body, _cookies in answers]
            # The purchase deleted first is not there to change.
            assert statuses[2] in (200, 404) and max(statuses[:2] + statuses[3:]) < 300, answers
            now, fields = await _read(alice, drill)
            price = None if now["price"] is None else f"{float(now['price']):g}"
            assert (fields["Cost"], fields["Seller"], fields["Since"]) == (
                price,
                now["vendor"],
                now["purchased_at"],
            )
            assert fields["Stock"] == str(now["quantity"])


@pytest.mark.parametrize("how", ["add", "change", "remove"])
async def test_a_purchase_while_its_class_gains_a_following_field_on_postgresql(
    postgres_schema_database: str, how: str
) -> None:
    """The class editor writes the price into a new field of every Thing while
    a purchase changes that price: whichever is saved second sees the other,
    so the field holds the price there is. The editor locks no Thing's row;
    the workspace's tree lock alone keeps the two apart."""

    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for n in range(12):
            cls = await alice.ok("POST", "/api/classes", {"name": f"Asset {n}", "fields": []})
            drill = await alice.thing(
                f"Drill {n}",
                class_ids=[cls["id"]],
                price="1.00",
                currency="EUR",
                purchased_at="2026-01-01",
            )
            path = f"/api/things/{drill['id']}/purchases"
            latest = (
                await alice.ok("POST", path, {"total": "2.00", "purchased_at": "2026-02-01"})
            )["purchase"]
            purchase = {
                "add": ("POST", path, {"total": "20.00", "purchased_at": "2026-06-01"}),
                "change": ("PATCH", f"{path}/{latest['id']}", {"total": "20.00"}),
                "remove": ("DELETE", f"{path}/{latest['id']}"),
            }[how]

            async def buy(delay: float = n * 0.004, call=purchase):
                # At another point of the class's save each time.
                await asyncio.sleep(delay)
                return await alice.call(*call)

            answers = await asyncio.gather(
                alice.call(
                    "PUT",
                    f"/api/classes/{cls['id']}",
                    {
                        "name": cls["name"],
                        "updated_at": cls["updated_at"],
                        "fields": [
                            {
                                "name": "Paid",
                                "type": "number",
                                "follows": {"column": "price"},
                                "copy_values_from": {"column": "price"},
                            }
                        ],
                    },
                ),
                buy(),
            )
            assert max(status for status, _body, _cookies in answers) < 300, answers
            now = await alice.ok("GET", f"/api/things/{drill['id']}")
            [paid] = now["applied_classes"][0]["fields"]
            assert float(paid["value"]) == float(now["price"]), n
