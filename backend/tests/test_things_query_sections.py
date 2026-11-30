"""The built-in classes in the search: ``details.<field>`` and
``purchase.<field>`` for their own fields and those a workspace adds,
``price``/``bought``/``warranty`` filters with partial dates, ``sort:`` by
them, a class of one's own called Details, and 422s that point at the token.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.export_support import import_own, own_zip, upload_own
from tests.test_builtin_fields import _with_field
from tests.test_lists_export import _with_lists
from tests.test_things_query_api import _invalid, _names
from tests.test_things_table import _page, _walk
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


async def test_shop_is_a_key_of_its_own_as_maker_is(api_database) -> None:
    alice = await member(api_database, "sections-shop")
    await alice.thing("Cable", vendor="AliExpress")
    await alice.thing("Drive", vendor="Banggood")
    await alice.thing("Lamp", vendor="IKEA")
    await alice.thing("Rack")
    everything = ["Cable", "Drive", "Lamp", "Rack"]

    for query in [
        "shop:aliexpress",
        "purchase.shop:aliexpress",
        "SHOP:express",
        'shop="AliExpress"',
    ]:
        assert await _names(alice, query) == ["Cable"], query
    assert await _names(alice, "shop=express") == []
    assert await _names(alice, "shop:*") == ["Cable", "Drive", "Lamp"]
    for query in ["!shop:*", "!shop", "-shop:*", "!purchase.shop"]:
        assert await _names(alice, query) == ["Rack"], query
    assert await _names(alice, "-shop:ikea") == ["Cable", "Drive", "Rack"]
    assert await _names(alice, "shop:ikea OR shop:banggood") == ["Drive", "Lamp"]
    # ``shop`` and ``purchase.shop`` are one key: ``shop:any`` lets go of either.
    assert await _names(alice, "purchase.shop:ikea shop:any") == everything
    assert await _names(alice, "shop:ikea purchase.shop:any") == everything

    # Any case, missing last both ways, page after page.
    by_shop = ["Cable", "Drive", "Lamp", "Rack"]
    for query in ["sort:shop", "sort:purchase.shop", "sort:Shop:asc"]:
        assert [item["name"] for item in await _walk(alice, 1, q=query)] == by_shop, query
    down = ["Lamp", "Drive", "Cable", "Rack"]
    for query in ["sort:shop:desc", "sort:purchase.shop:desc"]:
        assert [item["name"] for item in await _walk(alice, 1, q=query)] == down, query
    assert await _order(alice, "shop:* sort:shop:desc") == ["Lamp", "Drive", "Cable"]


async def test_details_and_purchase_are_no_name_for_a_class(api_database, storage) -> None:
    alice = await member(api_database, "sections-reserved")
    await _shop(alice)

    # Any name the search reads as ``details`` or ``purchase``, on create and on rename.
    for name, section in [
        ("Details", "Details"),
        ("DETAILS", "Details"),
        ("details!", "Details"),
        ("Purchase", "Purchase & warranty"),
    ]:
        status, body, _ = await alice.call(
            "POST", "/api/classes", {"name": name, "fields": [{"name": "Model", "type": "text"}]}
        )
        assert status == 422, (name, status, body)
        assert body["detail"]["code"] == "class.name_reserved"
        assert body["detail"]["message"] == f"Reserved for the built-in {section} section"
    rig = await alice.ok("POST", "/api/classes", {"name": "Detail rig", "fields": []})
    status, body, _ = await alice.edit_class(
        f"/api/classes/{rig['id']}", {"name": "purchase", "fields": []}
    )
    assert (status, body["detail"]["code"]) == (422, "class.name_reserved")
    # A name that only starts like one is free, and ``details.*`` is the section.
    assert (await alice.ok("GET", f"/api/classes/{rig['id']}"))["name"] == "Detail rig"
    assert await _names(alice, "details.manufacturer:amd") == ["Ryzen box"]
    assert await _names(alice, "class:detail_rig") == []

    # An import brings a class called Details under the next free name; a list
    # keeps the section's paths and follows the class's own fields to it.
    bob = await member(api_database, "sections-reserved-import")
    classes = [
        {"id": "c1", "name": "Details", "fields": [{"id": "f1", "name": "Grade", "type": "text"}]}
    ]
    things = [
        {
            "id": "t1",
            "name": "Lamp",
            "manufacturer": "AMD",
            "classes": ["c1"],
            "values": [{"field": "f1", "text": "A"}],
        },
    ]
    lists = {
        "lists": [
            {
                "name": "Graded",
                "kind": "dynamic",
                "q": "details.manufacturer:amd details.grade:a",
                "view": "table",
                "columns": ["name", "details.serial_number", "details.grade"],
                "sort": "field",
                "sort_field": "details.grade",
            }
        ]
    }
    data = _with_lists(own_zip(things, classes=classes), lists)
    status, preview = await upload_own(bob, data)
    assert status == 201
    assert preview["preview"]["classes"] == [
        {"exported_name": "Details", "name": "Details (2)", "matched": False}
    ]
    await import_own(api_database, bob, data)
    assert [item["name"] for item in (await bob.ok("GET", "/api/classes"))["items"]] == [
        "Details (2)"
    ]
    (graded,) = (await bob.ok("GET", "/api/lists"))["items"]
    assert graded["q"] == "details.manufacturer:amd details_2.grade:a"
    assert graded["columns"] == ["name", "details.serial_number", "details_2.grade"]
    assert graded["sort_field"] == "details_2.grade"
    assert await _names(bob, graded["q"]) == ["Lamp"]


async def test_a_field_added_under_a_short_name_is_the_added_one(api_database) -> None:
    alice = await member(api_database, "sections-short-name")
    await _shop(alice)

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
        "bought is a date: write 2025, 2025-06, 2025-06-14, today or -7d",
        "2025-13",
    )
    assert await _invalid(alice, "warranty<soon") == (
        "warranty is a date: write 2025, 2025-06, 2025-06-14, today or -7d",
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


async def test_a_table_and_a_sort_read_a_field_added_to_a_section(api_database) -> None:
    alice = await member(api_database, "sections-columns")
    await _shop(alice)
    nuc = next(item for item in (await alice.ok("GET", "/api/things", q="nuc"))["items"])
    await alice.ok("DELETE", f"/api/things/{nuc['id']}/builtin/purchase")

    page = await _page(
        alice,
        q="sort:purchase.order:desc",
        fields=["purchase.order", "details.firmware", "details.manufacturer", "purchase.nothing"],
    )
    by_name = {item["name"]: item["fields"] for item in page["items"]}
    assert by_name["Ryzen box"] == {
        "purchase.order": "3",
        "details.firmware": "1.2.0",
        # A built-in field of its own is a column of the Thing, not asked this way.
        "details.manufacturer": None,
        "purchase.nothing": None,
    }
    # A Thing that no longer shows Purchase & warranty has none of its fields.
    assert by_name["NUC"]["purchase.order"] is None
    assert by_name["Rack"]["details.firmware"] is None
    # The older ``sort=field`` reads it too.
    legacy = await _page(alice, sort="field", sort_field="details.firmware", direction="desc")
    assert legacy["items"][0]["name"] == "Ryzen box"


async def test_ranges_and_a_currency_after_the_amount(api_database) -> None:
    alice = await member(api_database, "sections-ranges")
    await _shop(alice)

    # Both ends count; a year or month is all of its days.
    assert await _names(alice, "price:400..1500") == ["NUC", "Ryzen box"]
    assert await _names(alice, "purchase.price=401..1500") == ["Ryzen box"]
    assert await _names(alice, "price:1,5..400") == ["NUC"]
    assert await _names(alice, "bought:2025-01..2025-06") == ["Old drive", "Ryzen box"]
    assert await _names(alice, "bought:2024..2025-03") == ["NUC", "Ryzen box"]
    assert await _names(alice, "warranty:2025..2026") == ["NUC"]
    assert await _names(alice, "-bought:2025-01..2025-06") == ["NUC", "Rack"]
    # A class field's number too, its unit allowed on each end.
    assert await _names(alice, "purchase.order:2..5") == ["Ryzen box"]
    # A currency after the amount keeps that currency alone; without one, any.
    assert await _names(alice, "price:>100eur") == ["Ryzen box"]
    assert await _names(alice, "price>100 USD") == []
    assert await _names(alice, "price>100usd") == ["NUC"]
    assert await _names(alice, "price<500usd") == ["NUC"]
    assert await _names(alice, "price<500eur") == []
    assert await _names(alice, "price:100..2000EUR") == ["Ryzen box"]
    assert await _names(alice, "price:100eur..2000eur") == ["Ryzen box"]
    assert await _names(alice, "-price>100usd") == ["Old drive", "Rack", "Ryzen box"]
    # A quoted value is one value, never a range.
    assert await _invalid(alice, 'price:"1..2"') == (
        "price is a number: compare it with a number",
        '"1..2"',
    )


async def test_a_currency_that_is_no_iso_code_is_pointed_at(api_database) -> None:
    alice = await member(api_database, "sections-currency-unknown")
    await _shop(alice)

    assert await _invalid(alice, "price:>1000eru") == ("Unknown currency", "eru")
    assert await _invalid(alice, "price>1000ERU") == ("Unknown currency", "ERU")
    assert await _invalid(alice, "price:100..500xyz") == ("Unknown currency", "xyz")
    assert await _invalid(alice, "price:100xyz..500") == ("Unknown currency", "xyz")
    assert await _invalid(alice, "purchase.currency:eru") == ("Unknown currency", "eru")
    assert await _invalid(alice, "purchase.currency!=xyz") == ("Unknown currency", "xyz")
    # A real code no Thing is priced in finds nothing; a withdrawn one is a code too.
    assert await _names(alice, "price>0gbp") == []
    assert await _names(alice, "price:1..5000hrk") == []
    assert await _names(alice, "purchase.currency:jpy") == []
    assert await _names(alice, "purchase.currency:*") == ["NUC", "Ryzen box"]


async def test_a_bad_range_or_currency_points_at_its_part(api_database) -> None:
    alice = await member(api_database, "sections-ranges-bad")
    await _shop(alice)

    assert await _invalid(alice, "price:100..abc") == (
        "price is a number: compare it with a number",
        "abc",
    )
    assert await _invalid(alice, "price:x..5") == (
        "price is a number: compare it with a number",
        "x",
    )
    assert await _invalid(alice, "bought:2025-01..2025-13") == (
        "bought is a date: write 2025, 2025-06, 2025-06-14, today or -7d",
        "2025-13",
    )
    assert await _invalid(alice, "price:100..") == ("Put a value on each side of ..", "100..")
    assert await _invalid(alice, "price>1..5") == (
        "A range goes after :, as in price:1..5",
        "price>1..5",
    )
    assert await _invalid(alice, "price:1eur..5usd") == ("A range is in one currency", "usd")
    assert await _invalid(alice, "price>12ab") == (
        "price is a number: compare it with a number",
        "12ab",
    )
    # A currency is the price's alone.
    assert await _invalid(alice, "details.quantity>0eur") == (
        "details.quantity is a number: compare it with a number",
        "0eur",
    )
    assert await _invalid(alice, "purchase.order>5eur") == (
        "Purchase & warranty.Order is a number field: compare it with a number",
        "5eur",
    )
