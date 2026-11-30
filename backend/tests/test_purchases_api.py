"""A Thing's purchases: each time it was bought, what the Thing's purchase
fields read (its latest purchase), the stock a purchase adds, the price of
one against all of them, receipts among its documents, and that nobody
outside the workspace reaches them.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from inator_backend_kit import DiskSpaceGuard

from app.infrastructure.file_store import DiskFileStore, get_file_store
from tests.files_support import PDF
from tests.things_support import member

pytestmark = pytest.mark.asyncio


@pytest.fixture
def file_store(tmp_path: Path) -> Iterator[DiskFileStore]:
    from app.main import app

    store = DiskFileStore(tmp_path / "thing-files", DiskSpaceGuard(tmp_path, 0))
    app.dependency_overrides[get_file_store] = lambda: store
    try:
        yield store
    finally:
        app.dependency_overrides.pop(get_file_store, None)


def _path(thing: dict, purchase: dict | None = None) -> str:
    base = f"/api/things/{thing['id']}/purchases"
    return f"{base}/{purchase['id']}" if purchase else base


async def _thing(person, thing: dict) -> dict:
    return await person.ok("GET", f"/api/things/{thing['id']}")


def _bought(thing: dict) -> tuple:
    return (
        thing["purchased_at"],
        thing["vendor"],
        thing["link"],
        thing["price"],
        thing["currency"],
        thing["quantity"],
    )


async def _events(person, thing: dict) -> list[dict]:
    return (await person.ok("GET", f"/api/things/{thing['id']}/events"))["items"]


async def test_a_thing_saved_with_a_purchase_has_it_as_its_one_purchase(api_database) -> None:
    alice = await member(api_database, "alice")
    batteries = await alice.thing(
        "AA batteries",
        quantity=4,
        purchased_at="2026-10-01",
        price="2.50",
        currency="EUR",
        vendor="Bauhaus",
    )

    listed = await alice.ok("GET", _path(batteries))

    [purchase] = listed["items"]
    assert (purchase["purchased_at"], purchase["vendor"], purchase["quantity"]) == (
        "2026-10-01",
        "Bauhaus",
        4,
    )
    # The Thing's price is what one cost: the purchase is all four of them.
    assert (purchase["total"], purchase["unit_price"], purchase["currency"]) == (
        "10.00",
        "2.50",
        "EUR",
    )
    assert (await alice.ok("GET", _path(await alice.thing("Nothing bought"))))["items"] == []


async def test_buying_more_adds_to_the_stock_and_the_thing_reads_as_the_latest_purchase(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    atom = await alice.thing(
        "M5 Atom Lite", quantity=2, purchased_at="2026-09-01", price="7.00", vendor="M5Stack"
    )

    saved = await alice.ok(
        "POST",
        _path(atom),
        {
            "purchased_at": "2026-11-20",
            "vendor": "AliExpress",
            "link": "https://aliexpress.example/item/1",
            "quantity": 5,
            "total": "30.00",
            "currency": "EUR",
        },
    )

    assert saved["thing_quantity"] == 7
    assert saved["purchase"]["unit_price"] == "6.00"
    assert _bought(await _thing(alice, atom)) == (
        "2026-11-20",
        "AliExpress",
        "https://aliexpress.example/item/1",
        "6.00",
        "EUR",
        7,
    )
    listed = await alice.ok("GET", _path(atom))
    assert [item["vendor"] for item in listed["items"]] == ["AliExpress", "M5Stack"]
    # One History entry says both: what was bought and the stock it added.
    newest = (await _events(alice, atom))[0]
    assert newest["event_type"] == "purchase_added"
    assert newest["payload"]["quantity"] == {"from": 2, "to": 7}
    assert newest["payload"]["purchase"]["vendor"] == "AliExpress"


async def test_a_press_of_minus_after_a_purchase_is_its_own_history_entry(api_database) -> None:
    alice = await member(api_database, "alice")
    atom = await alice.thing("M5 Atom Lite", quantity=2, price="7.00", currency="EUR")
    await alice.ok("POST", _path(atom), {"quantity": 3, "unit_price": "7.00"})

    await alice.ok("PATCH", f"/api/things/{atom['id']}", {"quantity": 4})

    kinds = [entry["event_type"] for entry in await _events(alice, atom)]
    assert kinds[:2] == ["updated", "purchase_added"]
    added = (await _events(alice, atom))[1]
    assert added["payload"]["quantity"] == {"from": 2, "to": 5}


async def test_the_first_purchase_counts_in_the_quantity_already_unless_it_says_otherwise(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill", quantity=1)

    first = await alice.ok("POST", _path(drill), {"vendor": "Bauhaus", "unit_price": "99.00"})
    assert first["thing_quantity"] == 1
    assert "quantity" not in (await _events(alice, drill))[0]["payload"]

    second = await alice.ok(
        "POST", _path(drill), {"vendor": "Bauhaus", "unit_price": "99.00", "add_to_stock": False}
    )
    assert second["thing_quantity"] == 1

    tape = await alice.thing("Tape", quantity=1)
    stocked = await alice.ok("POST", _path(tape), {"quantity": 3, "add_to_stock": True})
    assert stocked["thing_quantity"] == 4


async def test_a_price_is_sent_as_the_total_or_as_one_never_both(api_database) -> None:
    alice = await member(api_database, "alice")
    screws = await alice.thing("Screws")

    by_unit = await alice.ok("POST", _path(screws), {"quantity": 3, "unit_price": "1.99"})
    assert (by_unit["purchase"]["total"], by_unit["purchase"]["unit_price"]) == ("5.97", "1.99")
    by_total = await alice.ok("POST", _path(screws), {"quantity": 3, "total": "10.00"})
    assert (by_total["purchase"]["total"], by_total["purchase"]["unit_price"]) == ("10.00", "3.33")
    # A price with no currency is the workspace's.
    assert by_total["purchase"]["currency"] == "EUR"

    status, body, _ = await alice.call(
        "POST", _path(screws), {"quantity": 3, "total": "10.00", "unit_price": "3.33"}
    )
    assert status == 422, body


async def test_the_average_and_the_cheapest_are_per_currency(api_database) -> None:
    alice = await member(api_database, "alice")
    atom = await alice.thing("M5 Atom Lite")
    for vendor, quantity, total, currency, day in (
        ("M5Stack", 2, "16.00", "EUR", "2026-01-10"),
        ("AliExpress", 10, "60.00", "EUR", "2026-03-10"),
        ("Pimoroni", 1, "9.00", "GBP", "2026-05-10"),
        ("Local", 1, None, None, "2026-06-10"),
    ):
        await alice.ok(
            "POST",
            _path(atom),
            {
                "vendor": vendor,
                "quantity": quantity,
                "total": total,
                "currency": currency,
                "purchased_at": day,
            },
        )

    stats = (await alice.ok("GET", _path(atom)))["stats"]

    by_currency = {line["currency"]: line for line in stats}
    assert set(by_currency) == {"EUR", "GBP"}
    # 76.00 for twelve: weighted by how many, not the mean of 8.00 and 6.00.
    assert by_currency["EUR"]["average_unit_price"] == "6.33"
    assert by_currency["EUR"]["purchases"] == 2
    assert by_currency["EUR"]["cheapest"]["vendor"] == "AliExpress"
    assert by_currency["EUR"]["cheapest"]["unit_price"] == "6.00"
    assert by_currency["GBP"]["average_unit_price"] == "9.00"


async def test_the_latest_purchase_is_the_latest_day_not_the_last_recorded(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp", purchased_at="2026-06-01", vendor="IKEA")

    await alice.ok("POST", _path(lamp), {"purchased_at": "2025-01-01", "vendor": "Old receipt"})
    await alice.ok("POST", _path(lamp), {"vendor": "No day"})

    assert (await _thing(alice, lamp))["vendor"] == "IKEA"
    listed = await alice.ok("GET", _path(lamp))
    assert [item["vendor"] for item in listed["items"]] == ["IKEA", "Old receipt", "No day"]


async def test_editing_a_purchase_changes_the_thing_only_through_its_latest_one(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    atom = await alice.thing(
        "M5 Atom Lite", quantity=2, purchased_at="2026-09-01", price="7.00", currency="EUR"
    )
    first = (await alice.ok("GET", _path(atom)))["items"][0]
    latest = (
        await alice.ok(
            "POST",
            _path(atom),
            {"purchased_at": "2026-11-01", "quantity": 5, "total": "30.00", "vendor": "Ali"},
        )
    )["purchase"]

    # How many of the latest changes: the price of one stays, the stock too.
    edited = await alice.ok("PATCH", _path(atom, latest), {"quantity": 4})
    assert (edited["purchase"]["total"], edited["purchase"]["unit_price"]) == ("24.00", "6.00")
    assert edited["thing_quantity"] == 7

    await alice.ok("PATCH", _path(atom, latest), {"unit_price": "5.50", "vendor": "AliExpress"})
    assert _bought(await _thing(alice, atom))[1:5] == (
        "AliExpress",
        None,
        "5.50",
        "EUR",
    )
    # An earlier one leaves the Thing as it is.
    await alice.ok("PATCH", _path(atom, first), {"vendor": "M5Stack"})
    assert (await _thing(alice, atom))["vendor"] == "AliExpress"
    entry = (await _events(alice, atom))[0]
    assert entry["event_type"] == "purchase_updated"
    assert entry["payload"]["changes"]["vendor"] == {"from": None, "to": "M5Stack"}


async def test_deleting_a_purchase_keeps_the_stock_and_shows_the_one_before(api_database) -> None:
    alice = await member(api_database, "alice")
    atom = await alice.thing(
        "M5 Atom Lite", quantity=2, purchased_at="2026-09-01", price="7.00", vendor="M5Stack"
    )
    latest = (
        await alice.ok(
            "POST", _path(atom), {"purchased_at": "2026-11-01", "quantity": 5, "vendor": "Ali"}
        )
    )["purchase"]

    await alice.ok("DELETE", _path(atom, latest))

    thing = await _thing(alice, atom)
    assert (thing["quantity"], thing["vendor"], thing["price"]) == (7, "M5Stack", "7.00")
    assert (await _events(alice, atom))[0]["event_type"] == "purchase_removed"

    [only] = (await alice.ok("GET", _path(atom)))["items"]
    await alice.ok("DELETE", _path(atom, only))
    thing = await _thing(alice, atom)
    assert (thing["purchased_at"], thing["vendor"], thing["price"], thing["quantity"]) == (
        None,
        None,
        None,
        7,
    )


async def test_the_thing_form_edits_its_latest_purchase_and_clearing_it_removes_the_only_one(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill", price="99.00", currency="EUR", vendor="Bauhaus")

    await alice.ok("PATCH", f"/api/things/{drill['id']}", {"price": "89.00", "vendor": "OBI"})

    [purchase] = (await alice.ok("GET", _path(drill)))["items"]
    assert (purchase["vendor"], purchase["unit_price"], purchase["total"]) == (
        "OBI",
        "89.00",
        "89.00",
    )

    await alice.ok("PATCH", f"/api/things/{drill['id']}", {"price": None, "vendor": None})
    assert (await alice.ok("GET", _path(drill)))["items"] == []

    # Set again from the form: a first purchase once more.
    await alice.ok("PATCH", f"/api/things/{drill['id']}", {"purchased_at": "2026-11-30"})
    [again] = (await alice.ok("GET", _path(drill)))["items"]
    assert again["purchased_at"] == "2026-11-30"


async def test_a_bulk_edit_of_the_vendor_reaches_each_things_latest_purchase(api_database) -> None:
    alice = await member(api_database, "alice")
    a = await alice.thing("A", vendor="Shop", purchased_at="2026-01-01")
    b = await alice.thing("B")
    await alice.ok("POST", _path(a), {"vendor": "Older", "purchased_at": "2025-01-01"})

    await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {"ids": [a["id"], b["id"]], "edit": {"set": {"vendor": "Hardware"}}},
    )

    assert [item["vendor"] for item in (await alice.ok("GET", _path(a)))["items"]] == [
        "Hardware",
        "Older",
    ]
    assert [item["vendor"] for item in (await alice.ok("GET", _path(b)))["items"]] == ["Hardware"]


async def test_hiding_the_purchase_block_drops_its_purchases(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill", price="99.00", currency="EUR")
    await alice.ok("POST", _path(drill), {"unit_price": "89.00"})

    await alice.ok("PATCH", f"/api/things/{drill['id']}", {"purchase_shown": False})

    assert (await alice.ok("GET", _path(drill)))["items"] == []


async def test_a_receipt_is_one_of_the_things_own_documents(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    other = await alice.thing("Saw")
    status, receipt = await alice.upload(
        f"/api/things/{drill['id']}/documents", PDF, "receipt.pdf", kind="receipt"
    )
    assert status == 201, receipt
    status, elsewhere = await alice.upload(
        f"/api/things/{other['id']}/documents", PDF, "saw.pdf", kind="receipt"
    )
    assert status == 201, elsewhere

    saved = await alice.ok("POST", _path(drill), {"receipt_file_id": receipt["id"]})
    assert (saved["purchase"]["receipt_file_id"], saved["purchase"]["receipt_name"]) == (
        receipt["id"],
        "receipt.pdf",
    )
    status, body, _ = await alice.call("POST", _path(drill), {"receipt_file_id": elsewhere["id"]})
    assert status == 400 and body["detail"]["code"] == "purchase.receipt_not_found", body

    # The document deleted: the purchase stays, with no receipt.
    await alice.ok("DELETE", f"/api/things/{drill['id']}/documents/{receipt['id']}")
    [purchase] = (await alice.ok("GET", _path(drill)))["items"]
    assert purchase["receipt_file_id"] is None


async def test_nobody_outside_the_workspace_reaches_a_purchase(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    drill = await alice.thing("Drill", price="99.00", currency="EUR")
    [purchase] = (await alice.ok("GET", _path(drill)))["items"]
    own = await bob.thing("Bob's drill")

    for method, path, payload in (
        ("GET", _path(drill), None),
        ("POST", _path(drill), {"vendor": "x"}),
        ("PATCH", _path(drill, purchase), {"vendor": "x"}),
        ("DELETE", _path(drill, purchase), None),
    ):
        status, body, _ = await bob.call(method, path, payload)
        assert status == 404 and body["detail"]["code"] == "thing.not_found", (method, body)
    # Alice's purchase under Bob's own Thing answers as no purchase at all.
    status, body, _ = await bob.call("PATCH", _path(own, purchase), {"vendor": "x"})
    assert status == 404 and body["detail"]["code"] == "purchase.not_found", body
