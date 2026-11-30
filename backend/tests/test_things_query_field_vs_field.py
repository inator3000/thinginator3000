"""A search compares a field with another field of the same Thing.

``quantity<consumable.keep`` finds each Thing below its own minimum: after
``<``, ``<=``, ``>`` or ``>=`` a value written as a field is that field of the
Thing, a number against a number, a date against a date. A Thing without
either value is not found. ``:``, ``=`` and ``!=`` keep their value as
written. Every test runs on SQLite and PostgreSQL.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _found(alice, q: str) -> list[str]:
    status, body, _ = await alice.call("GET", "/api/things", q=q)
    assert status == 200, (q, status, body)
    return sorted(t["name"] for t in body["items"])


async def _invalid(alice, q: str) -> tuple[str, str]:
    """The 422's message and the part of ``q`` it points at."""

    status, body, _ = await alice.call("GET", "/api/things", q=q)
    assert status == 422, (q, status, body)
    detail = body["detail"]
    assert detail["code"] == "thing.query_invalid"
    return detail["message"], q[detail["params"]["start"] : detail["params"]["end"]]


async def _stock(alice) -> dict:
    consumable = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Consumable",
            "fields": [
                {"name": "Keep", "type": "number", "unit": "pcs"},
                {"name": "Restock by", "type": "date"},
                {"name": "Note", "type": "text"},
            ],
        },
    )
    keep, restock, note = (item["id"] for item in consumable["fields"])

    async def stocked(name: str, quantity: int, minimum: str | None, **more) -> dict:
        values = [{"field_id": keep, "value": minimum}] if minimum is not None else []
        if "restock" in more:
            values.append({"field_id": restock, "value": more.pop("restock")})
        if "note" in more:
            values.append({"field_id": note, "value": more.pop("note")})
        return await alice.thing(
            name,
            quantity=quantity,
            class_ids=[consumable["id"]],
            field_values=values,
            **more,
        )

    await stocked(
        "atom", 2, "3", restock="2026-06-01", warranty_until="2026-01-01", note="ask quantity"
    )
    await stocked("cable", 5, "3", restock="2026-06-01", warranty_until="2027-01-01")
    await stocked("exact", 3, "3")
    await stocked("no minimum", 1, None)
    await alice.thing("loose", quantity=1, purchased_at="2025-01-01", warranty_until="2026-01-01")
    former = await stocked("former", 1, "9")
    await alice.ok("PATCH", f"/api/things/{former['id']}", {"remove_class_ids": [consumable["id"]]})
    return consumable


@pytest.mark.parametrize(
    ("q", "want"),
    [
        ("class:consumable quantity<consumable.keep", ["atom"]),
        ("quantity<consumable.keep", ["atom"]),
        ("quantity<=consumable.keep", ["atom", "exact"]),
        ("qty>=Consumable.Keep", ["cable", "exact"]),
        ("consumable.keep>quantity", ["atom"]),
        # ``key:<value`` reads as ``key<value``, as with a written number.
        ("quantity:<consumable.keep", ["atom"]),
        # Leaving them out keeps what the term leaves out, those without a minimum too.
        ("-quantity<consumable.keep", ["cable", "exact", "former", "loose", "no minimum"]),
        ("quantity<consumable.keep OR quantity>4", ["atom", "cable"]),
        # Dates: a built-in one against a date field, and two built-in ones.
        ("warranty<consumable.restock_by", ["atom"]),
        ("consumable.restock_by<=warranty", ["cable"]),
        ("bought<warranty", ["loose"]),
        ("purchase.bought<purchase.warranty", ["loose"]),
        # A value that names no field is still a value.
        ("quantity<2", ["former", "loose", "no minimum"]),
        ("warranty<today", ["atom", "loose"]),
        # ``:``, ``=`` and ``!=`` keep their value as written.
        ("consumable.note:quantity", ["atom"]),
    ],
)
async def test_a_field_is_compared_with_another_field_of_the_same_thing(
    api_database, q: str, want: list[str]
) -> None:
    alice = await member(api_database, "alice")
    await _stock(alice)

    assert await _found(alice, q) == want, q


async def test_a_rule_flags_each_thing_below_its_own_minimum(api_database) -> None:
    alice = await member(api_database, "alice")
    await _stock(alice)
    rule = await alice.ok(
        "POST",
        "/api/maintenance/rules",
        {"name": "Low stock", "q": "class:consumable quantity<consumable.keep"},
    )

    page = await alice.ok("GET", f"/api/maintenance/rules/{rule['id']}/things")

    assert [item["thing"]["name"] for item in page["items"]] == ["atom"]


@pytest.mark.parametrize(
    ("q", "message", "at"),
    [
        (
            "quantity<consumable.restock_by",
            (
                "quantity is a number and consumable.restock_by a date: "
                "compare a number with a number, a date with a date"
            ),
            "consumable.restock_by",
        ),
        (
            "consumable.restock_by>=qty",
            (
                "consumable.restock_by is a date and qty a number: "
                "compare a number with a number, a date with a date"
            ),
            "qty",
        ),
        (
            "quantity<consumable.note",
            "consumable.note is text: only a number or a date is compared with another field",
            "consumable.note",
        ),
        (
            "maker<quantity",
            "maker is text: only a number or a date is compared with another field",
            "maker",
        ),
        (
            "name>model",
            "name is text: only a number or a date is compared with another field",
            "name",
        ),
        (
            "added<warranty",
            (
                "added is a moment (when it happened): only a number or a date is compared "
                "with another field"
            ),
            "added",
        ),
        ("quantity<consumable.nope", 'Consumable has no field "nope"', "nope"),
        ("quantity<nope.keep", 'There is no class "nope"', "nope"),
        ("status<quantity", "status is no field to compare with quantity", "status"),
        ("sum(price)>price", "sum(price) is compared with a number, not a field", "price"),
    ],
)
async def test_a_comparison_of_fields_that_do_not_fit_points_at_the_misfit(
    api_database, q: str, message: str, at: str
) -> None:
    alice = await member(api_database, "alice")
    await _stock(alice)

    assert await _invalid(alice, q) == (message, at)


async def test_a_quoted_value_is_a_value_not_a_field(api_database) -> None:
    alice = await member(api_database, "alice")
    await _stock(alice)

    message, at = await _invalid(alice, 'quantity<"consumable.keep"')

    assert (message, at) == ("quantity is a number: compare it with a number", '"consumable.keep"')
