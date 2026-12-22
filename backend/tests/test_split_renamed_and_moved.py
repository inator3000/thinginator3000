"""A Thing bought more than once, then split, its class renamed, and the whole
workspace moved: money, links between fields and saved searches still agree.
"""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, things_by_name
from tests.files_support import PDF
from tests.test_what_things_cost import _csv, _paid, _spend
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _cost(owner: Member, name: str) -> str | None:
    thing = (await things_by_name(owner))[name]
    return next(
        item["value"]
        for cls in thing["applied_classes"]
        for item in cls["fields"]
        if item["name"] == "Paid each"
    )


async def _purchases(owner: Member, name: str) -> list[tuple]:
    thing = (await things_by_name(owner))[name]
    items = (await owner.ok("GET", f"/api/things/{thing['id']}/purchases"))["items"]
    return [
        (row["purchased_at"], row["quantity"], row["total"], row["receipt_name"]) for row in items
    ]


async def _state(owner: Member) -> dict:
    rows = await _csv(owner, "/api/things.csv?totals=true")
    return {
        "paid": await _paid(owner),
        "months": await _spend(owner),
        "csv": [(row["Name"], row["Total"]) for row in rows],
        "fans": await _purchases(owner, "Fans"),
        "in the case": await _purchases(owner, "Spare fans"),
        "costs": [await _cost(owner, name) for name in ("Fans", "Spare fans")],
        "found": [
            row["name"]
            for row in (
                await owner.ok(
                    "GET", "/api/things", q='class:"Case fans" case_fans.paid_each>9 sort:name'
                )
            )["items"]
        ],
        "searches": sorted(
            [row["q"] for row in (await owner.ok("GET", "/api/maintenance/rules"))["items"]]
            + [row["q"] for row in (await owner.ok("GET", "/api/lists"))["items"]]
        ),
    }


async def test_a_split_and_renamed_workspace_moves_with_the_same_money_and_links(
    api_database, storage
) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    fan = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Fan",
            "fields": [{"name": "Each", "type": "number", "follows": {"column": "price"}}],
        },
    )
    await alice.ok("POST", "/api/maintenance/rules", {"name": "Dear", "q": "class:fan fan.each>9"})
    await alice.ok("POST", "/api/lists", {"name": "Fans", "kind": "dynamic", "q": "fan.each>9"})
    fans = await alice.thing(
        "Fans",
        quantity=15,
        price="10.00",
        currency="EUR",
        purchased_at="2026-10-02",
        class_ids=[fan["id"]],
    )
    path = f"/api/things/{fans['id']}"
    status, bill = await alice.upload(f"{path}/documents", PDF, "bill.pdf")
    assert status == 201
    # An older purchase, noted later and cheaper: the shown one stays.
    await alice.ok(
        "POST",
        f"{path}/purchases",
        {
            "quantity": 5,
            "total": "20.00",
            "currency": "EUR",
            "purchased_at": "2026-08-02",
            "receipt_file_id": bill["id"],
            "add_to_stock": False,
        },
    )
    drawer = await alice.thing("Drawer")
    before = (await _paid(alice), await _spend(alice))
    assert before[0] == {"EUR": "170.00"}
    await alice.ok("POST", f"{path}/move", {"parent_id": drawer["id"], "quantity": 3})
    assert (await _paid(alice), await _spend(alice)) == before
    [spare] = (await alice.ok("GET", "/api/things", parent_id=drawer["id"]))["items"]
    await alice.ok("PATCH", f"/api/things/{spare['id']}", {"name": "Spare fans"})

    read = await alice.ok("GET", f"/api/classes/{fan['id']}")
    await alice.edit_class_ok(
        f"/api/classes/{fan['id']}",
        {
            "name": "Case fans",
            "fields": [
                {
                    "id": read["fields"][0]["id"],
                    "name": "Paid each",
                    "type": "number",
                    "follows": {"column": "price"},
                }
            ],
        },
    )
    here = await _state(alice)
    assert here["paid"] == {"EUR": "170.00"}
    assert here["costs"] == ["10", "10"]
    assert here["found"] == ["Fans", "Spare fans"]
    assert here["searches"] == [
        "case_fans.paid_each>9",
        'class:"Case fans" case_fans.paid_each>9',
    ]
    assert here["fans"] == [
        ("2026-10-02", 12, "120.00", None),
        ("2026-08-02", 5, "20.00", "bill.pdf"),
    ]

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)
    assert (done["preview"]["warnings"], done["result"]["warnings"]) == ([], [])
    assert await _state(bob) == here

    # The link works on in both: a dearer purchase changes the field.
    for owner in (alice, bob):
        thing = (await things_by_name(owner))["Spare fans"]
        await owner.ok(
            "POST",
            f"/api/things/{thing['id']}/purchases",
            {"quantity": 1, "total": "12.00", "currency": "EUR", "purchased_at": "2026-12-01"},
        )
        assert await _cost(owner, "Spare fans") == "12"
        assert await _paid(owner) == {"EUR": "182.00"}
