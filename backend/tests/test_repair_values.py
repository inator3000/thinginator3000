"""``scripts.repair_values``: what 1.0.0 stored wrong, listed and put right.

The old version is played by ``before_the_update``: a split records a purchase
for the part and leaves the source's whole, a purchase command reaches no
following field, and a copy loses which values were set by hand.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from inator_backend_kit import uuid7
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError

from app.application.things import duplicate, purchases, repair
from db.models import Thing, ThingEvent, ThingFieldUnfollowed, ThingPurchase, utc_now
from scripts.repair_values import repair_values
from tests.export_support import fetch_export, import_own
from tests.test_what_things_cost import _paid
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


@contextmanager
def before_the_update() -> Iterator[None]:
    async def own_purchase(db, source, moved, count):
        await purchases.follow_thing(db, moved)

    async def reaches_nothing(db, thing, before):
        thing.updated_at = utc_now()

    with pytest.MonkeyPatch.context() as old:
        old.setattr(purchases, "share", own_purchase)
        old.setattr(purchases, "_hand_on", reaches_nothing)
        old.setattr(
            duplicate,
            "_COPIED_ROWS",
            tuple(row for row in duplicate._COPIED_ROWS if row is not ThingFieldUnfollowed),
        )
        yield


async def _run(database, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    status = await repair_values(argv, database.session_factory, out)
    return status, out.getvalue()


async def _list(database) -> dict:
    status, text = await _run(database, "--json", "-")
    assert status == 0
    return json.loads(text)


async def _lines(database, what: str = "splits") -> dict[str, str | None]:
    """Each listed Thing: why it needs a look, None where it is certain."""

    return {
        line["thing"]["name"]: line["reason"]
        for workspace in (await _list(database))["workspaces"]
        for line in workspace[what]
    }


async def _write(database, *more: str) -> str:
    status, text = await _run(database, "--write", (await _list(database))["code"], *more)
    assert status == 0, text
    # A second run finds nothing left to write.
    assert await _run(database, "--write", "0") == (0, "Nothing to write.\n")
    return text


async def _split(person: Member, thing: dict, count: int, name: str) -> dict:
    """``count`` of ``thing`` moved into a new place, and called ``name``."""

    place = await person.thing(f"Box of {name}")
    path = f"/api/things/{thing['id']}/move"
    await person.ok("POST", path, {"parent_id": place["id"], "quantity": count})
    [part] = (await person.ok("GET", "/api/things", parent_id=place["id"]))["items"]
    return await person.ok("PATCH", f"/api/things/{part['id']}", {"name": name})


async def _bought(person: Member, thing: dict) -> list[tuple]:
    rows = (await person.ok("GET", f"/api/things/{thing['id']}/purchases"))["items"]
    return [(row["quantity"], row["total"], row["currency"]) for row in rows]


async def _fans(person: Member, name: str = "Fans", **more) -> dict:
    fields = {"quantity": 15, "price": "10.00", "currency": "EUR", "purchased_at": "2026-12-01"}
    return await person.thing(name, **{**fields, **more})


async def _buy(person: Member, thing: dict, quantity: int, total: str, **more) -> dict:
    return await person.ok(
        "POST",
        f"/api/things/{thing['id']}/purchases",
        {"quantity": quantity, "total": total, "currency": "EUR", **more},
    )


async def _events(database, thing: dict, kind: str) -> list[ThingEvent]:
    async with database.session_factory() as db:
        rows = await db.execute(
            select(ThingEvent)
            .where(ThingEvent.thing_id == UUID(thing["id"]), ThingEvent.event_type == kind)
            .order_by(ThingEvent.id)
        )
        return list(rows.scalars())


# -- splits ---------------------------------------------------------------------


async def test_split_pieces_leave_the_purchase_they_were_bought_in(api_database) -> None:
    alice = await member(api_database, "alice")
    fans = await _fans(alice)
    with before_the_update():
        case = await _split(alice, fans, 3, "In the case")
        desk = await _split(alice, fans, 4, "On the desk")
        spare = await _split(alice, case, 1, "Spare")
    # Split since: right already, and what it took stays taken.
    await _split(alice, fans, 2, "In the car")
    await _split(alice, await _fans(alice, name="Screws"), 5, "Loose screws")
    counted_twice = {"EUR": "380.00"}
    assert await _paid(alice) == counted_twice

    listed = await _list(api_database)
    [workspace] = [one for one in listed["workspaces"] if one["splits"]]
    assert workspace["cost"] == {"EUR": {"is": "380.00", "will_be": "300.00"}}
    assert {line["thing"]["name"] for line in workspace["splits"]} == {"Fans", "In the case"}
    # Listing changes nothing.
    assert await _paid(alice) == counted_twice
    assert (await _list(api_database))["code"] == listed["code"]

    await _write(api_database)
    assert await _paid(alice) == {"EUR": "300.00"}
    assert [await _bought(alice, thing) for thing in (fans, case, desk, spare)] == [
        [(6, "60.00", "EUR")],
        [(2, "20.00", "EUR")],
        [(4, "40.00", "EUR")],
        [(1, "10.00", "EUR")],
    ]
    [entry] = await _events(api_database, fans, "purchase_updated")
    assert entry.payload["changes"] == {
        "quantity": {"from": 13, "to": 6},
        "total": {"from": "130.00", "to": "60.00"},
    }
    # Split again after the repair: still nothing to repair.
    await _split(alice, fans, 1, "Lent")
    assert await _lines(api_database) == {}
    assert await _paid(alice) == {"EUR": "300.00"}


async def test_what_was_paid_is_kept_to_the_cent(api_database) -> None:
    alice = await member(api_database, "alice")
    cables = await alice.thing("Cables")
    await alice.ok("PATCH", f"/api/things/{cables['id']}", {"quantity": 3})
    await _buy(alice, cables, 3, "10.00")
    with before_the_update():
        await _split(alice, cables, 2, "Two cables")
    assert await _paid(alice) == {"EUR": "16.66"}
    await _write(api_database)
    assert await _paid(alice) == {"EUR": "10.00"}


async def test_a_split_from_before_purchases_were_kept_is_right(api_database) -> None:
    alice = await member(api_database, "alice")
    fans = await _fans(alice)
    with before_the_update():
        part = await _split(alice, fans, 3, "In the case")
    async with api_database.session_factory() as db, db.begin():
        # As migration 0063 moved what each of the two said into its table.
        await db.execute(delete(ThingPurchase))
        for thing_id, quantity in ((fans["id"], 12), (part["id"], 3)):
            thing = await db.get(Thing, UUID(thing_id))
            db.add(
                ThingPurchase(
                    id=uuid7(),
                    workspace_id=thing.workspace_id,
                    thing_id=thing.id,
                    quantity=quantity,
                    total=Decimal(10) * quantity,
                    currency="EUR",
                    purchased_at=thing.purchased_at,
                    shown=True,
                    created_at=thing.created_at,
                )
            )
    assert await _lines(api_database) == {}
    assert await _paid(alice) == {"EUR": "150.00"}


@pytest.mark.parametrize(
    ("older", "reason", "after"),
    [
        # Two of the five are of the one shown (it keeps a piece), three older.
        ({"quantity": 5, "total": "50.00"}, None, [(1, "10.00", "EUR"), (2, "20.00", "EUR")]),
        ({"quantity": 5, "total": "20.00"}, "which_purchase", None),
        ({"quantity": 5, "total": "50.00", "currency": "USD"}, "which_purchase", None),
    ],
)
async def test_pieces_of_several_purchases_need_one_price(
    api_database, older, reason, after
) -> None:
    alice = await member(api_database, "alice")
    fans = await _fans(alice, quantity=3)
    await _buy(alice, fans, **older, purchased_at="2026-11-01")
    before = await _bought(alice, fans)
    with before_the_update():
        await _split(alice, fans, 5, "In the case")
    assert await _lines(api_database) == {"Fans": reason}
    await _write(api_database) if reason is None else None
    assert await _bought(alice, fans) == (after or before)


async def test_what_happened_to_the_things_since(api_database) -> None:
    """Purchases added since stay whole, a count changed by hand says nothing,
    a price put right since is the price; anything unclear is left alone."""

    alice = await member(api_database, "alice")
    names = (
        "bought more",
        "used up",
        "repriced",
        "edited",
        "removed",
        "emptied",
        "corrected",
        "part deleted",
        "part free",
        "part fewer",
        "part without",
        "entry gone",
    )
    things = {name: await _fans(alice, name=name) for name in names}
    parts = {}
    with before_the_update():
        for name, thing in things.items():
            parts[name] = await _split(alice, thing, 3, f"{name}: part")

    def path(name: str, of: dict = things) -> str:
        return f"/api/things/{of[name]['id']}"

    async def purchase(name: str, of: dict = things) -> str:
        [row] = (await alice.ok("GET", f"{path(name, of)}/purchases"))["items"]
        return f"{path(name, of)}/purchases/{row['id']}"

    await _buy(alice, things["bought more"], 5, "100.00", purchased_at="2026-12-20")
    await alice.ok("PATCH", path("used up"), {"quantity": 2})
    await alice.ok("PATCH", path("repriced"), {"price": "12.00"})
    await alice.ok("PATCH", await purchase("edited"), {"total": "99.00"})
    await alice.ok("DELETE", await purchase("removed"))
    await _buy(alice, things["removed"], 12, "120.00")
    await alice.ok("PATCH", path("emptied"), {"price": None})
    await alice.ok("PATCH", await purchase("corrected"), {"quantity": 12})
    await alice.ok("DELETE", path("part deleted", parts))
    await alice.ok("PATCH", await purchase("part free", parts), {"total": "0.00"})
    await alice.ok("PATCH", await purchase("part fewer", parts), {"quantity": 1})
    await alice.ok("DELETE", await purchase("part without", parts))
    async with api_database.session_factory() as db, db.begin():
        await db.execute(
            delete(ThingEvent).where(
                ThingEvent.thing_id == UUID(things["entry gone"]["id"]),
                ThingEvent.event_type == "split_into",
            )
        )
    bought = {name: await _bought(alice, thing) for name, thing in things.items()}

    assert await _lines(api_database) == {
        "bought more": None,
        "used up": None,
        "repriced": None,
        "edited": "purchase_changed",
        "emptied": "purchase_removed",
        "part deleted": "part_deleted",
        "part free": "part_purchase_changed",
        "part fewer": "part_purchase_changed",
        "part without": "part_purchase_gone",
        "entry gone": "entry_deleted",
    }
    [workspace] = (await _list(api_database))["workspaces"][-1:]
    assert (workspace["right"], workspace["corrected_by_hand"]) == (1, 1)

    await _write(api_database)
    assert {name: await _bought(alice, thing) for name, thing in things.items()} == {
        **bought,
        "bought more": [(5, "100.00", "EUR"), (12, "120.00", "EUR")],
        "used up": [(12, "120.00", "EUR")],
        "repriced": [(12, "144.00", "EUR")],
    }


async def test_a_change_no_entry_tells_of_needs_a_look(api_database) -> None:
    alice = await member(api_database, "alice")
    fans = await _fans(alice)
    with before_the_update():
        await _split(alice, fans, 3, "In the case")
    async with api_database.session_factory() as db, db.begin():
        await db.execute(
            update(ThingPurchase)
            .where(ThingPurchase.thing_id == UUID(fans["id"]))
            .values(updated_at=utc_now() + timedelta(days=1))
        )
    assert await _lines(api_database) == {"Fans": "no_entry"}


async def test_the_update_is_dated_by_the_splits_around_it(api_database) -> None:
    """A part that lost its purchase no longer says how it was split; the
    splits before and after it do."""

    alice = await member(api_database, "alice")

    async def lost(name: str) -> None:
        part = await _split(alice, await _fans(alice, name=name), 3, f"{name}: part")
        [row] = (await alice.ok("GET", f"/api/things/{part['id']}/purchases"))["items"]
        await alice.ok("DELETE", f"/api/things/{part['id']}/purchases/{row['id']}")

    with before_the_update():
        await lost("Old")
        await _split(alice, await _fans(alice), 3, "Known to be old")
        await lost("Just before")
    await _split(alice, await _fans(alice, name="Bolts"), 3, "Known to be new")
    await lost("New")
    assert await _lines(api_database) == {
        "Old": "part_purchase_gone",
        "Fans": None,
        "Just before": "part_purchase_gone",
    }


async def test_an_older_version_that_ran_again_is_told_by_each_split(api_database) -> None:
    alice = await member(api_database, "alice")
    await _split(alice, await _fans(alice, name="Bolts"), 3, "Divided")
    with before_the_update():
        await _split(alice, await _fans(alice), 3, "Counted twice")
    assert await _lines(api_database) == {"Fans": None}


async def test_an_imported_split_is_left_to_its_owner(api_database, storage) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    with before_the_update():
        await _split(alice, await _fans(alice), 3, "In the case")
    await import_own(api_database, bob, (await fetch_export(alice)).raw)
    listed = (await _list(api_database))["workspaces"]
    assert sorted(str(line["reason"]) for workspace in listed for line in workspace["splits"]) == [
        "None",
        "imported",
    ]


# -- writing --------------------------------------------------------------------


async def test_a_list_that_is_no_longer_true_is_not_written(api_database, monkeypatch) -> None:
    alice = await member(api_database, "alice")
    fans = await _fans(alice)
    with before_the_update():
        await _split(alice, fans, 3, "In the case")
    old = (await _list(api_database))["code"]
    await alice.ok("PATCH", f"/api/things/{fans['id']}", {"notes": "Quiet"})
    status, text = await _run(api_database, "--write", old)
    assert (status, "Nothing was written" in text) == (1, True)
    assert await _bought(alice, fans) == [(15, "150.00", "EUR")]

    # Changed between the check of the code and the workspace's lock.
    code = (await _list(api_database))["code"]
    write = repair.write

    async def late(db, plan, also):
        await alice.ok("PATCH", f"/api/things/{fans['id']}", {"notes": "Loud"})
        await write(db, plan, also)

    monkeypatch.setattr(repair, "write", late)
    status, text = await _run(api_database, "--write", code)
    assert (status, "nothing written" in text) == (1, True)
    assert await _bought(alice, fans) == [(15, "150.00", "EUR")]


async def test_the_list_is_read_in_a_transaction_that_cannot_write(
    api_database, monkeypatch
) -> None:
    if api_database.engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL refuses the write")
    await member(api_database, "alice")

    async def writes(db):
        await db.execute(delete(ThingEvent))

    monkeypatch.setattr(repair, "survey", writes)
    with pytest.raises(DBAPIError, match="read-only transaction"):
        await _run(api_database)


# -- fields that follow ------------------------------------------------------------


async def _asset(person: Member) -> dict:
    return await person.ok(
        "POST",
        "/api/classes",
        {
            "name": "Asset",
            "name_template": "Fan of {Cost}",
            "fields": [
                {"name": "Cost", "type": "number", "follows": {"column": "price"}},
                {"name": "Seller", "type": "text", "follows": {"column": "vendor"}},
            ],
        },
    )


async def _values(person: Member, thing: dict) -> dict[str, str | None]:
    now = await person.ok("GET", f"/api/things/{thing['id']}")
    [asset] = [cls for cls in now["applied_classes"] if cls["name"] == "Asset"]
    return {field["name"]: field["value"] for field in asset["fields"]}


async def test_fields_behind_their_source_take_it_unless_set_by_hand(api_database) -> None:
    alice = await member(api_database, "alice")
    asset = await _asset(alice)
    cost = asset["fields"][0]["id"]

    async def fan(name: str) -> dict:
        return await _fans(alice, name=name, class_ids=[asset["id"]], vendor="Shop")

    async def by_hand(thing: dict) -> None:
        values = {"field_values": [{"field_id": cost, "value": "7"}]}
        await alice.ok("PATCH", f"/api/things/{thing['id']}", values)

    async def copy(thing: dict, name: str) -> dict:
        made = await alice.ok("POST", f"/api/things/{thing['id']}/duplicate")
        return await alice.ok("PATCH", f"/api/things/{made['id']}", {"name": name})

    with before_the_update():
        behind, own, source = await fan("Behind"), await fan("Own"), await fan("Source")
        in_step = await copy(source, "Copy in step")
        await by_hand(own)
        lost = await copy(own, "Copy of own")
        for thing in (behind, own, in_step, lost):
            await _buy(alice, thing, 1, "12.00", purchased_at="2026-12-20", vendor="Shop")
    # Began to follow later, and nothing filled it.
    read = await alice.ok("GET", f"/api/classes/{asset['id']}")
    fields = [
        {
            "id": field["id"],
            "name": field["name"],
            "type": field["type"],
            "follows": {"column": column},
        }
        for field, column in zip(read["fields"], ("price", "vendor"), strict=True)
    ]
    await alice.edit_class_ok(
        f"/api/classes/{asset['id']}",
        {
            "name": "Asset",
            "fields": [
                *fields,
                {"name": "Pieces", "type": "number", "follows": {"column": "quantity"}},
            ],
        },
    )
    assert (await _values(alice, behind))["Cost"] == "10"

    [workspace] = (await _list(api_database))["workspaces"][-1:]
    found = {
        (line["thing"]["name"], line["field"]): (line["is"], line["will_be"], line["reason"])
        for line in workspace["fields"]
        if line["field"] != "Pieces"
    }
    assert found == {
        ("Behind", "Cost"): ("10", "12", None),
        ("Copy in step", "Cost"): ("10", "12", None),
        ("Copy of own", "Cost"): ("7", "12", "copied"),
    }
    assert {line["reason"] for line in workspace["fields"] if line["field"] == "Pieces"} == {
        "empty"
    }

    text = await _write(api_database)
    assert "0 split, 2 fields" in text
    costs = [(await _values(alice, thing))["Cost"] for thing in (behind, in_step, own, lost)]
    assert costs == ["12", "12", "7", "7"]
    assert (await _values(alice, behind))["Pieces"] is None
    [*_, entry] = await _events(api_database, behind, "fields_changed")
    assert [(one["from"], one["to"]) for one in entry.payload["changes"]] == [("10", "12")]

    # Its owner knows better: named by its key, it is written too.
    [key] = [line["key"] for line in workspace["fields"] if line["reason"] == "copied"]
    code = (await _list(api_database))["code"]
    assert (await _run(api_database, "--write", code, "--also", f"{key}x"))[0] == 1
    assert (await _run(api_database, "--write", code, "--also", key))[0] == 0
    assert (await _values(alice, lost))["Cost"] == "12"


async def test_a_name_made_of_a_field_follows_and_a_default_is_no_lag(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Plain",
            "fields": [
                {
                    "name": "Seller",
                    "type": "text",
                    "default": "Unknown",
                    "follows": {"column": "vendor"},
                }
            ],
        },
    )
    [plain] = [
        cls for cls in (await alice.ok("GET", "/api/classes"))["items"] if cls["name"] == "Plain"
    ]
    await alice.thing("Without a seller", class_ids=[plain["id"]])
    asset = await _asset(alice)
    named = await alice.ok(
        "POST", "/api/things", {"class_ids": [asset["id"]], "price": "10.00", "currency": "EUR"}
    )
    with before_the_update():
        await _buy(alice, named, 1, "12.00")
    assert named["name"] == "Fan of 10"
    [workspace] = (await _list(api_database))["workspaces"][-1:]
    assert [line["field"] for line in workspace["fields"]] == ["Cost"]
    await _write(api_database)
    assert (await alice.ok("GET", f"/api/things/{named['id']}"))["name"] == "Fan of 12"
