"""A Thing's purchases in a Thinginator export and back: each purchase comes
along with its receipt, the Thing's purchase fields read as the one shown
there, and its quantity is the exported one (an import adds nothing to the stock); an export from before
purchases makes the Thing's purchase fields its one purchase; past the limit
or unreadable, purchases are left out with a warning.
"""

from __future__ import annotations

import pytest

from app.contracts.purchases import PURCHASE_MAX
from tests.export_support import (
    fetch_export,
    import_own,
    own_zip,
    things_by_name,
    warning_counts,
)
from tests.files_support import PDF
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _purchases(person, thing: dict) -> list[dict]:
    return (await person.ok("GET", f"/api/things/{thing['id']}/purchases"))["items"]


def _kept(items: list[dict]) -> list[tuple]:
    return [
        (item["purchased_at"], item["vendor"], item["quantity"], item["total"], item["currency"])
        for item in items
    ]


async def test_each_purchase_comes_through_a_round_trip(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    atom = await alice.thing(
        "M5 Atom Lite", quantity=2, purchased_at="2026-09-01", price="8.00", vendor="M5Stack"
    )
    await alice.ok(
        "POST",
        f"/api/things/{atom['id']}/purchases",
        {
            "purchased_at": "2026-11-20",
            "vendor": "AliExpress",
            "link": "https://aliexpress.example/item/1",
            "quantity": 5,
            "total": "30.00",
            "currency": "EUR",
        },
    )
    theirs = _kept(await _purchases(alice, atom))

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    copy = (await things_by_name(bob))["M5 Atom Lite"]
    assert _kept(await _purchases(bob, copy)) == theirs
    assert (copy["vendor"], copy["price"], copy["link"], copy["quantity"]) == (
        "AliExpress",
        "6.00",
        "https://aliexpress.example/item/1",
        7,
    )


async def _bought_twice(alice) -> dict:
    """A cable that shows its May purchase, corrected since to a day before
    the other one's; the other one has a receipt."""

    cable = await alice.thing(
        "Cable", price="10.00", currency="EUR", purchased_at="2026-05-01", vendor="NewShop"
    )
    status, receipt = await alice.upload(
        f"/api/things/{cable['id']}/documents", PDF, "receipt.pdf", kind="receipt"
    )
    assert status == 201, receipt
    await alice.ok(
        "POST",
        f"/api/things/{cable['id']}/purchases",
        {
            "quantity": 1,
            "total": "3.00",
            "currency": "EUR",
            "purchased_at": "2026-01-01",
            "vendor": "OldShop",
            "receipt_file_id": receipt["id"],
        },
    )
    return await alice.ok("PATCH", f"/api/things/{cable['id']}", {"purchased_at": "2025-05-01"})


async def test_the_shown_purchase_and_the_receipt_are_the_same_after_a_move(
    api_database, storage
) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    cable = await _bought_twice(alice)

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    copy = (await things_by_name(bob))["Cable"]
    fields = ("price", "currency", "purchased_at", "vendor")
    assert [copy[key] for key in fields] == [cable[key] for key in fields]
    assert [copy[key] for key in fields] == ["10.00", "EUR", "2025-05-01", "NewShop"]
    receipts = {item["vendor"]: item["receipt_name"] for item in await _purchases(bob, copy)}
    assert receipts == {"NewShop": None, "OldShop": "receipt.pdf"}
    # The next edit of the price is that purchase's, here as there.
    await bob.ok("PATCH", f"/api/things/{copy['id']}", {"price": "11.00"})
    totals = {item["vendor"]: item["total"] for item in await _purchases(bob, copy)}
    assert totals == {"NewShop": "11.00", "OldShop": "3.00"}


async def test_of_two_purchases_alike_the_one_marked_shown_is_shown(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    alike = {"vendor": "Shop", "currency": "EUR", "purchased_at": "2026-05-01"}
    rows = [
        alike | {"quantity": 1, "total": "2.00", "shown": True},
        alike | {"quantity": 5, "total": "10.00"},
    ]
    data = own_zip([{"id": "t1", "name": "Cell", "price": "2.00", "purchases": rows} | alike])

    await import_own(api_database, bob, data)

    cell = (await things_by_name(bob))["Cell"]
    await bob.ok("PATCH", f"/api/things/{cell['id']}", {"price": "3.00"})
    totals = {item["quantity"]: item["total"] for item in await _purchases(bob, cell)}
    assert totals == {1: "3.00", 5: "10.00"}


async def test_an_older_export_shows_the_purchase_its_fields_agree_with(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    rows = [
        {"vendor": "NewShop", "quantity": 2, "total": "20.00", "purchased_at": "2025-05-01"},
        {"vendor": "OldShop", "quantity": 1, "total": "3.00", "purchased_at": "2026-01-01"},
    ]
    rows = [row | {"currency": "EUR"} for row in rows]
    shown = {"vendor": "NewShop", "price": "10.00", "currency": "EUR", "purchased_at": "2025-05-01"}
    data = own_zip(
        [
            {"id": "t1", "name": "Cable", "purchases": rows, **shown},
            # Every purchase field was cleared there: none is shown.
            {"id": "t2", "name": "Tape", "purchases": rows},
        ],
        manifest={"version": 4},
    )

    await import_own(api_database, bob, data)

    things = await things_by_name(bob)
    assert (things["Cable"]["price"], things["Cable"]["vendor"]) == ("10.00", "NewShop")
    assert (things["Tape"]["price"], things["Tape"]["vendor"]) == (None, None)
    assert len(await _purchases(bob, things["Tape"])) == 2


async def test_an_export_from_before_purchases_makes_its_fields_its_one_purchase(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "AA batteries",
                "quantity": 4,
                "purchased_at": "2026-10-01",
                "price": "2.50",
                "currency": "EUR",
                "vendor": "Bauhaus",
            }
        ]
    )

    await import_own(api_database, bob, data)

    batteries = (await things_by_name(bob))["AA batteries"]
    assert _kept(await _purchases(bob, batteries)) == [("2026-10-01", "Bauhaus", 4, "10.00", "EUR")]


async def test_purchases_past_the_limit_or_unreadable_are_left_out(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    rows = [{"vendor": f"Shop {n}", "quantity": 1} for n in range(PURCHASE_MAX + 2)]
    rows[0] = {"vendor": "First", "quantity": 0, "total": "-5", "currency": "EUR"}
    data = own_zip([{"id": "t1", "name": "Screws", "vendor": "Shop 1", "purchases": rows}])

    done = await import_own(api_database, bob, data)

    screws = (await things_by_name(bob))["Screws"]
    kept = await _purchases(bob, screws)
    assert len(kept) == PURCHASE_MAX
    first = next(item for item in kept if item["vendor"] == "First")
    # A quantity below one is one; a price that cannot be is dropped.
    assert (first["quantity"], first["total"]) == (1, None)
    counts = warning_counts(done["preview"]["warnings"])
    assert counts["purchase_left_out"] == 2
    assert counts["price_dropped"] == 1


async def test_a_total_past_a_price_comes_back_while_its_price_of_one_fits(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    most = "999999999999.99"
    pallet = await alice.thing("Pallet", quantity=2, price=most, currency="EUR")
    assert [item["total"] for item in await _purchases(alice, pallet)] == ["1999999999999.98"]

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    copy = (await things_by_name(bob))["Pallet"]
    assert [item["total"] for item in await _purchases(bob, copy)] == ["1999999999999.98"]
    assert copy["price"] == most

    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Crate",
                "purchases": [{"quantity": 1, "total": "1999999999999.98", "currency": "EUR"}],
            }
        ]
    )
    done = await import_own(api_database, bob, data)

    crate = (await things_by_name(bob))["Crate"]
    # One of it would cost more than any price: left without one, with a warning.
    assert [item["total"] for item in await _purchases(bob, crate)] == [None]
    assert crate["price"] is None
    assert warning_counts(done["preview"]["warnings"])["price_dropped"] == 1
