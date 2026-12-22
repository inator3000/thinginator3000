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
from sqlalchemy import select

from app.infrastructure.file_store import DiskFileStore, get_file_store
from db.models import ThingBulkEdit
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


async def _bought_twice(person) -> dict:
    """A Thing bought at Shop (one for 10.00), then two more at Market (12.00 each)."""

    thing = await person.thing(
        "Atom", purchased_at="2026-10-01", price="10.00", currency="EUR", vendor="Shop"
    )
    await person.ok(
        "POST",
        _path(thing),
        {"purchased_at": "2026-11-01", "vendor": "Market", "quantity": 2, "unit_price": "12.00"},
    )
    return await _thing(person, thing)


async def _rows_of(person, thing: dict) -> list[tuple]:
    items = (await person.ok("GET", _path(thing)))["items"]
    return sorted(
        (item["vendor"] or "", item["purchased_at"], item["quantity"], item["total"])
        for item in items
    )


SHOP = ("Shop", "2026-10-01", 1, "10.00")


async def test_the_form_keeps_writing_the_purchase_it_shows_after_its_day_is_cleared(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    atom = await _bought_twice(alice)
    path = f"/api/things/{atom['id']}"

    await alice.ok("PATCH", path, {"purchased_at": None})

    # The day the form cleared stays cleared; the Shop purchase is not shown.
    read = await _thing(alice, atom)
    assert (read["purchased_at"], read["vendor"], read["price"]) == (None, "Market", "12.00")
    assert await _rows_of(alice, atom) == [("Market", None, 2, "24.00"), SHOP]

    # The next save writes that same purchase again.
    await alice.ok("PATCH", path, {"vendor": "Bazaar", "price": "11.00"})
    assert await _rows_of(alice, atom) == [("Bazaar", None, 2, "22.00"), SHOP]


async def test_clearing_every_purchase_field_removes_the_shown_purchase_only(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    atom = await _bought_twice(alice)
    path = f"/api/things/{atom['id']}"
    cleared = {"purchased_at": None, "vendor": None, "price": None, "link": None}

    await alice.ok("PATCH", path, cleared)

    read = await _thing(alice, atom)
    assert (read["purchased_at"], read["vendor"], read["price"], read["link"]) == (
        None,
        None,
        None,
        None,
    )
    # The stock is set apart: removing a purchase leaves it.
    assert read["quantity"] == atom["quantity"]
    assert await _rows_of(alice, atom) == [SHOP]

    # Written again from the form: one more purchase, of one.
    await alice.ok("PATCH", path, {"vendor": "Kiosk", "price": "9.00"})
    assert await _rows_of(alice, atom) == [("Kiosk", None, 1, "9.00"), SHOP]


@pytest.mark.parametrize(
    "clear",
    [["purchased_at"], ["purchased_at", "vendor", "price", "link"]],
    ids=["day", "everything"],
)
async def test_a_bulk_clear_of_a_purchase_bought_twice_undoes(
    api_database, file_store, clear
) -> None:
    alice = await member(api_database, "alice")
    atom = await _bought_twice(alice)
    status, receipt = await alice.upload(
        f"/api/things/{atom['id']}/documents", PDF, "receipt.pdf", kind="receipt"
    )
    assert status == 201, receipt
    market = next(
        item for item in (await alice.ok("GET", _path(atom)))["items"] if item["vendor"] == "Market"
    )
    await alice.ok("PATCH", _path(atom, market), {"receipt_file_id": receipt["id"]})
    before = await alice.ok("GET", _path(atom))

    body = await alice.ok(
        "POST", "/api/things:bulk-edit", {"ids": [atom["id"]], "edit": {"clear": clear}}
    )
    read = await _thing(alice, atom)
    assert all(read[key] is None for key in clear)
    assert SHOP in await _rows_of(alice, atom)

    await alice.ok("POST", f"/api/things:bulk-edit/{body['edit_id']}/undo")

    read = await _thing(alice, atom)
    assert (read["purchased_at"], read["vendor"], read["price"]) == (
        "2026-11-01",
        "Market",
        "12.00",
    )
    # The same purchases as before: ids, quantities, totals, the receipt, stats.
    assert await alice.ok("GET", _path(atom)) == before


async def test_a_bulk_edit_is_not_undone_over_a_purchase_recorded_since(api_database) -> None:
    # Its undo hides the Purchase block the edit showed again, which removes
    # the Thing's purchases: one bought after the edit is not taken with it.
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    await alice.ok("DELETE", f"/api/things/{drill['id']}/builtin/purchase")
    body = await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {
            "ids": [drill["id"]],
            "edit": {"set": {"purchased_at": "2026-11-20", "price": "50.00", "vendor": "Bulk"}},
        },
    )
    await alice.ok(
        "POST",
        _path(drill),
        {"purchased_at": "2026-10-01", "vendor": "Older", "quantity": 3, "unit_price": "40.00"},
    )
    bought = await alice.ok("GET", _path(drill))
    assert [item["vendor"] for item in bought["items"]] == ["Bulk", "Older"]

    status, answer, _ = await alice.call("POST", f"/api/things:bulk-edit/{body['edit_id']}/undo")

    assert status == 409 and answer["detail"]["code"] == "thing.bulk_edit_changed", answer
    assert await alice.ok("GET", _path(drill)) == bought
    assert (await _thing(alice, drill))["vendor"] == "Bulk"


async def test_an_edit_kept_without_the_mark_of_its_purchases_is_not_undone_over_them(
    api_database,
) -> None:
    # An edit kept before its purchases were marked: its undo would hide the
    # Purchase block again, so a Thing with any purchase refuses it.
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    await alice.ok("DELETE", f"/api/things/{drill['id']}/builtin/purchase")
    body = await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {
            "ids": [drill["id"]],
            "edit": {"set": {"purchased_at": "2026-11-20", "price": "50.00", "vendor": "Bulk"}},
        },
    )
    async with api_database.session_factory() as db:
        edit = (await db.execute(select(ThingBulkEdit))).scalar_one()
        edit.things = [
            {key: value for key, value in entry.items() if key != "purchases_left"}
            for entry in edit.things
        ]
        await db.commit()
    await alice.ok(
        "POST",
        _path(drill),
        {"purchased_at": "2026-10-01", "vendor": "Older", "quantity": 3, "unit_price": "40.00"},
    )
    bought = await alice.ok("GET", _path(drill))

    status, answer, _ = await alice.call("POST", f"/api/things:bulk-edit/{body['edit_id']}/undo")

    assert status == 409 and answer["detail"]["code"] == "thing.bulk_edit_changed", answer
    assert await alice.ok("GET", _path(drill)) == bought


async def test_a_bulk_edit_whose_purchases_are_as_it_left_them_undoes(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    await alice.ok("DELETE", f"/api/things/{drill['id']}/builtin/purchase")
    body = await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {"ids": [drill["id"]], "edit": {"set": {"price": "50.00", "vendor": "Bulk"}}},
    )

    await alice.ok("POST", f"/api/things:bulk-edit/{body['edit_id']}/undo")

    read = await _thing(alice, drill)
    assert (read["vendor"], read["price"]) == (None, None)
    assert (await alice.ok("GET", _path(drill)))["items"] == []


async def test_a_purchase_is_of_one_or_more(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    status, body, _ = await alice.call("POST", _path(drill), {"quantity": 0, "vendor": "OBI"})
    assert status == 422, body

    saved = (await alice.ok("POST", _path(drill), {"vendor": "OBI"}))["purchase"]
    status, body, _ = await alice.call("PATCH", _path(drill, saved), {"quantity": 0})
    assert status == 422, body
    assert (await alice.ok("GET", _path(drill)))["items"][0]["quantity"] == 1


async def test_the_largest_price_of_one_times_the_largest_quantity_is_a_total(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    most = "999999999999.99"
    pallet = await alice.thing("Pallet", quantity=2)

    # The Thing's own price, on a Thing of two: its purchase totals both.
    await alice.ok("PATCH", f"/api/things/{pallet['id']}", {"price": most})
    [first] = (await alice.ok("GET", _path(pallet)))["items"]
    assert (first["total"], first["unit_price"]) == ("1999999999999.98", most)

    saved = await alice.ok(
        "POST", _path(pallet), {"unit_price": most, "quantity": 1_000_000, "add_to_stock": False}
    )
    assert saved["purchase"]["unit_price"] == most
    assert (await _thing(alice, pallet))["price"] == most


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


async def test_a_purchase_recorded_on_a_thing_without_the_block_shows_it_and_stays(
    api_database,
) -> None:
    """Purchase & warranty switched off: a purchase recorded there shows the
    block again, as any value written into it does. Hidden, a later bulk edit
    of the currency would drop the purchase."""

    alice = await member(api_database, "alice")
    await alice.edit_class_ok(
        "/api/classes/builtin/purchase",
        {"hidden_fields": [], "fields": [{"name": "Order", "type": "text", "default": "none"}]},
    )
    shelf = await alice.thing("Shelf", purchase_shown=False)

    await alice.ok("POST", _path(shelf), {"total": "10.00", "currency": "EUR"})

    now = await _thing(alice, shelf)
    assert (now["purchase_shown"], now["price"]) == (True, "10.00")
    # The block's own fields start to apply with it.
    [order] = now["builtin_fields"]["purchase"]
    assert order["value"] == "none"
    shown = [
        entry for entry in await _events(alice, shelf) if entry["event_type"] == "builtin_added"
    ]
    assert [entry["payload"]["reason"] for entry in shown] == ["values_set"]

    await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {"ids": [shelf["id"]], "edit": {"set": {"currency": "USD"}}},
    )
    [kept] = (await alice.ok("GET", _path(shelf)))["items"]
    assert (kept["total"], kept["currency"]) == ("10.00", "USD")


async def test_an_older_purchase_recorded_changed_or_removed_makes_its_thing_the_last_changed(
    api_database,
) -> None:
    """One that is not the latest changes none of the Thing's own fields; it
    is an edit of the Thing all the same, as ``sort:changed`` reads it."""

    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill", purchased_at="2026-05-01", price="5.00", currency="EUR")
    saw = await alice.thing("Saw")

    async def last_changed() -> str:
        # The other one first: it leads until the purchase is saved.
        await alice.ok("PATCH", f"/api/things/{saw['id']}", {"notes": f"n{len(seen)}"})
        await change()
        found = await alice.ok("GET", "/api/things", q="sort:changed:desc")
        return found["items"][0]["name"]

    seen: list[str] = []
    made: dict = {}

    async def change() -> None:
        if not seen:
            made.update(
                await alice.ok(
                    "POST",
                    _path(drill),
                    {"purchased_at": "2020-01-01", "total": "2.00", "add_to_stock": False},
                )
            )
        elif len(seen) == 1:
            await alice.ok("PATCH", _path(drill, made["purchase"]), {"total": "3.00"})
        else:
            await alice.ok("DELETE", _path(drill, made["purchase"]))

    for _ in range(3):
        seen.append(await last_changed())
    assert seen == ["Drill", "Drill", "Drill"]


async def test_buying_more_stops_at_the_most_a_thing_can_be(api_database) -> None:
    alice = await member(api_database, "stockfull")
    screws = await alice.thing("Screws", quantity=999_998, purchased_at="2026-10-01")
    bought = {"purchased_at": "2026-10-02", "add_to_stock": True}
    status, body, _ = await alice.call("POST", _path(screws), {**bought, "quantity": 3})
    assert (status, body["detail"]["code"]) == (409, "purchase.stock_full")
    assert (await _thing(alice, screws))["quantity"] == 999_998
    await alice.ok("POST", _path(screws), {**bought, "quantity": 2})
    assert (await _thing(alice, screws))["quantity"] == 1_000_000


async def test_a_thing_holds_only_so_many_purchases(api_database, monkeypatch) -> None:
    monkeypatch.setattr("app.application.things.purchases.PURCHASE_MAX", 2)
    alice = await member(api_database, "purchasemax")
    screws = await alice.thing("Screws", purchased_at="2026-10-01")
    bought = {"purchased_at": "2026-10-02", "quantity": 1}
    await alice.ok("POST", _path(screws), bought)
    status, body, _ = await alice.call("POST", _path(screws), bought)
    assert status == 409, body
    assert len((await alice.ok("GET", _path(screws)))["items"]) == 2
