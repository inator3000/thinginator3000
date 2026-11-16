"""The built-in classes in the search: ``details.<field>`` and
``purchase.<field>`` for their own fields and those a workspace adds,
``price``/``bought``/``warranty`` filters with partial dates, ``sort:`` by
them, a class of one's own called Details, and 422s that point at the token.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.test_builtin_fields import _with_field
from tests.test_things_query_api import _invalid, _names
from tests.things_support import member

pytestmark = pytest.mark.asyncio

EVERYTHING = ["NUC", "Old drive", "Rack", "Ryzen box"]


async def _shop(alice) -> dict[str, str]:
    """Four Things and a field added to each built-in class.

    - Ryzen box: AMD, 1500 EUR, bought 2025-03-10, warranty to 2027-03-10, firmware 1.2.0, order 3
    - NUC: Intel, 400 USD, bought 2024-11-02, warranty to 2025-12-31, order 7
    - Old drive: Seagate, no price, bought 2025-06-20, no warranty
    - Rack: nothing
    """

    firmware = await _with_field(alice, "details", "Firmware")
    order = await _with_field(alice, "purchase", "Order", type="number")
    await alice.thing(
        "Ryzen box",
        manufacturer="AMD",
        price="1500",
        currency="EUR",
        purchased_at="2025-03-10",
        warranty_until="2027-03-10",
        field_values=[
            {"field_id": firmware, "value": "1.2.0"},
            {"field_id": order, "value": "3"},
        ],
    )
    await alice.thing(
        "NUC",
        manufacturer="Intel",
        price="400",
        currency="USD",
        purchased_at="2024-11-02",
        warranty_until="2025-12-31",
        field_values=[{"field_id": order, "value": "7"}],
    )
    await alice.thing("Old drive", manufacturer="Seagate", purchased_at="2025-06-20")
    await alice.thing("Rack")
    return {"firmware": firmware, "order": order}


async def _order(alice, q: str) -> list[str]:
    page = await alice.ok("GET", "/api/things", q=q, limit=200)
    return [item["name"] for item in page["items"]]


async def test_details_fields_are_the_columns_and_the_added_ones(api_database) -> None:
    alice = await member(api_database, "sections-details")
    await _shop(alice)

    assert await _names(alice, 'details.manufacturer:"AMD"') == ["Ryzen box"]
    assert await _names(alice, "maker:AMD") == ["Ryzen box"]
    assert await _names(alice, "Details.Maker=amd") == ["Ryzen box"]
    assert await _names(alice, "details.manufacturer!=amd") == ["NUC", "Old drive"]
    assert await _names(alice, "!details.manufacturer") == ["Rack"]
    # The field the workspace added: filtered like a class field.
    assert await _names(alice, "details.firmware:1.2") == ["Ryzen box"]
    assert await _names(alice, "details.firmware:*") == ["Ryzen box"]
    assert await _names(alice, "-details.firmware:*") == ["NUC", "Old drive", "Rack"]
    # ``details.manufacturer`` and ``maker`` are one key: ``maker:any`` lets go of it.
    assert await _names(alice, "details.manufacturer:amd maker:any") == EVERYTHING


async def test_price_bought_and_warranty_filter(api_database) -> None:
    alice = await member(api_database, "sections-purchase")
    await _shop(alice)

    for query in ["purchase.price>1000", "price>1000", "price:>1000", "purchase.price:>1000"]:
        assert await _names(alice, query) == ["Ryzen box"], query
    assert await _names(alice, "price<=400") == ["NUC"]
    assert await _names(alice, "price:400") == ["NUC"]
    # A Thing with no price is not "under 1000", and ``-`` keeps it.
    assert await _names(alice, "price<1000") == ["NUC"]
    assert await _names(alice, "-price>1000") == ["NUC", "Old drive", "Rack"]
    # A year or a month is all of its days.
    assert await _names(alice, "bought:2025") == ["Old drive", "Ryzen box"]
    assert await _names(alice, "bought:2025-03") == ["Ryzen box"]
    assert await _names(alice, "bought=2025-03-10") == ["Ryzen box"]
    assert await _names(alice, "bought:>2025-03") == ["Old drive"]
    assert await _names(alice, "bought>=2025-03") == ["Old drive", "Ryzen box"]
    assert await _names(alice, "bought<=2024") == ["NUC"]
    assert await _names(alice, "purchase.bought_on!=2025") == ["NUC"]
    assert await _names(alice, "warranty:<2026-01") == ["NUC"]
    assert await _names(alice, "warranty:>2026") == ["Ryzen box"]
    for query in ["!warranty", "!warranty:*", "-warranty:*", "!purchase.warranty_until"]:
        assert await _names(alice, query) == ["Old drive", "Rack"], query
    # The currency is its own field; a price compares the amount alone.
    assert await _names(alice, "purchase.currency:eur") == ["Ryzen box"]
    assert await _names(alice, "price>100 purchase.currency=usd") == ["NUC"]
    # The added number field compares as a number.
    assert await _names(alice, "purchase.order>5") == ["NUC"]
    assert await _names(alice, "purchase.order:>2") == ["NUC", "Ryzen box"]


async def test_sort_by_a_builtin_field_however_it_is_named(api_database) -> None:
    alice = await member(api_database, "sections-sort")
    await _shop(alice)

    by_price = ["Ryzen box", "NUC", "Old drive", "Rack"]
    assert await _order(alice, "sort:purchase.price:desc") == by_price
    assert await _order(alice, "sort:price:desc") == by_price
    assert await _order(alice, "price:>0 sort:price:desc") == ["Ryzen box", "NUC"]
    assert await _order(alice, "sort:details.manufacturer") == [
        "Ryzen box",
        "NUC",
        "Old drive",
        "Rack",
    ]
    assert await _order(alice, "sort:purchase.warranty") == [
        "NUC",
        "Ryzen box",
        "Old drive",
        "Rack",
    ]
    # A field added to a built-in class sorts as a class field.
    # Things without it last both ways, as for a class field.
    assert await _order(alice, "sort:purchase.order") == ["Ryzen box", "NUC", "Old drive", "Rack"]
    assert await _order(alice, "sort:purchase.order:desc") == [
        "NUC",
        "Ryzen box",
        "Old drive",
        "Rack",
    ]


async def test_a_class_called_details_keeps_its_own_fields(api_database) -> None:
    alice = await member(api_database, "sections-own-class")
    await _shop(alice)
    mine = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Details", "fields": [{"name": "Model", "type": "text"}]},
    )
    (model,) = mine["fields"]
    await alice.thing(
        "Lab rig",
        model="Z9",
        class_ids=[mine["id"]],
        field_values=[{"field_id": model["id"], "value": "X1"}],
    )
    await alice.thing("Spare rig", model="X1")

    # A field of one's own class Details is the class's, as before…
    assert await _names(alice, "details.model:x1") == ["Lab rig"]
    assert await _names(alice, "sort:details.model class:details") == ["Lab rig"]
    # …any other name the built-in class's, and ``model:`` is always the column.
    assert await _names(alice, "details.manufacturer:amd") == ["Ryzen box"]
    assert await _names(alice, "details.firmware:*") == ["Ryzen box"]
    assert await _names(alice, "model:x1") == ["Spare rig"]
    # The class's field is its own key: ``model:any`` does not let go of it.
    assert await _names(alice, "details.model:x1 model:any") == ["Lab rig"]

    # A field added under a short name of a built-in one (``vendor`` for the
    # shop) is the added field's; the page's name still reads the column.
    vendor = await _with_field(alice, "purchase", "Vendor")
    await alice.thing(
        "Cable", vendor="Amazon", field_values=[{"field_id": vendor, "value": "Kabel GmbH"}]
    )
    assert await _names(alice, "purchase.vendor:kabel") == ["Cable"]
    assert await _names(alice, "purchase.shop:amazon") == ["Cable"]
    assert await _names(alice, "purchase.vendor:amazon") == []
    assert await _names(alice, "purchase.vendor:kabel purchase.shop:any") == ["Cable"]
    assert await _names(alice, "purchase.shop:amazon purchase.vendor:any") == ["Cable"]


async def test_a_value_that_does_not_fit_points_at_itself(api_database) -> None:
    alice = await member(api_database, "sections-invalid")
    await _shop(alice)

    assert await _invalid(alice, "price>abc") == (
        "price is a number: compare it with a number",
        "abc",
    )
    assert await _invalid(alice, "purchase.price:>abc") == (
        "purchase.price is a number: compare it with a number",
        "abc",
    )
    assert await _invalid(alice, "bought:2025-13") == (
        "bought is a date: write 2025, 2025-06 or 2025-06-14",
        "2025-13",
    )
    assert await _invalid(alice, "warranty<soon") == (
        "warranty is a date: write 2025, 2025-06 or 2025-06-14",
        "soon",
    )
    assert await _invalid(alice, "details.colour:red") == (
        'Details has no field "colour"',
        "colour",
    )
    assert await _invalid(alice, "purchase.colour:red") == (
        'Purchase & warranty has no field "colour"',
        "colour",
    )
    assert await _invalid(alice, "details.quantity:*") == (
        "details.quantity:* is not a search: every Thing has one",
        "details.quantity:*",
    )
    assert await _invalid(alice, "maker>5") == (
        "maker is compared with : or = or !=, not >",
        "maker>5",
    )
    message, at = await _invalid(alice, "sort:purchase.link")
    assert message.startswith("There is no sort by purchase.link")
    assert at == "purchase.link"
