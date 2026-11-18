"""Web links: a class's ``url`` field and Purchase & warranty's Link take an
``http(s)`` address and nothing a click could run or lose, and an export
brings both back as they were."""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, own_zip, things_by_name
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

GOOD = "https://shop.example.com/p/12345?ref=Thinginator#specs"

REFUSED = [
    "javascript:alert(1)",
    "data:text/html,<b>hi</b>",
    "file:///etc/passwd",
    "ftp://example.com/file",
    "example.com/no-scheme",
    "https://",
    "https:///no-host",
    "https://exa mple.com/",
    "https://example.com:port/",
    "https://example.com/" + "a" * 2000,
]


async def _class_with_link(alice: Member) -> tuple[str, str]:
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Lens", "fields": [{"name": "Datasheet", "type": "url", "required": True}]},
    )
    (field,) = cls["fields"]
    assert field["type"] == "url"
    return cls["id"], field["id"]


async def test_a_url_field_keeps_an_http_address_and_refuses_anything_else(api_database) -> None:
    alice = await member(api_database, "alice")
    class_id, field_id = await _class_with_link(alice)
    lens = await alice.thing("Lens", class_ids=[class_id])
    # Required and empty: the Thing needs attention, as with a text field.
    assert lens["missing_required"] == ["Datasheet"]

    for bad in REFUSED:
        status, body, _ = await alice.call(
            "PUT",
            f"/api/things/{lens['id']}/fields",
            {"values": [{"field_id": field_id, "value": bad}]},
        )
        assert status == 422, bad
        # A long one is refused by the request's own bound before the field's rule.
        if len(bad) <= 2000:
            assert body["detail"]["code"] == "thing.invalid_url", bad
            assert body["detail"]["params"] == {"field": "Datasheet", "field_id": field_id}, bad

    saved = await alice.ok(
        "PUT",
        f"/api/things/{lens['id']}/fields",
        {"values": [{"field_id": field_id, "value": f"  {GOOD} "}]},
    )
    (applied,) = saved["applied_classes"]
    assert applied["fields"][0]["value"] == GOOD
    assert saved["missing_required"] == []
    # Upper-case schemes are schemes too.
    saved = await alice.ok(
        "PUT",
        f"/api/things/{lens['id']}/fields",
        {"values": [{"field_id": field_id, "value": "HTTP://example.com"}]},
    )
    assert saved["applied_classes"][0]["fields"][0]["value"] == "HTTP://example.com"


async def test_a_url_field_has_no_unit(api_database) -> None:
    alice = await member(api_database, "alice")
    status, _body, _ = await alice.call(
        "POST",
        "/api/classes",
        {"name": "Lens", "fields": [{"name": "Datasheet", "type": "url", "unit": "mm"}]},
    )
    assert status == 422
    status, _body, _ = await alice.call(
        "PUT",
        "/api/classes/builtin/purchase",
        {"fields": [{"name": "Manual", "type": "url", "unit": "mm"}]},
    )
    assert status == 422


async def test_a_things_link_takes_an_http_address_and_is_in_its_history(api_database) -> None:
    alice = await member(api_database, "alice")
    for bad in REFUSED:
        status, _body, _ = await alice.call("POST", "/api/things", {"name": "Kettle", "link": bad})
        assert status == 422, bad

    kettle = await alice.thing("Kettle", link=GOOD)
    assert kettle["link"] == GOOD
    status, _body, _ = await alice.call(
        "PATCH", f"/api/things/{kettle['id']}", {"link": "javascript:alert(1)"}
    )
    assert status == 422

    other = "http://other.example.org/kettle"
    changed = await alice.ok("PATCH", f"/api/things/{kettle['id']}", {"link": other})
    assert changed["link"] == other
    events = (await alice.ok("GET", f"/api/things/{kettle['id']}/events", limit=10))["items"]
    assert events[0]["payload"]["changes"]["link"] == {"from": GOOD, "to": other}

    # Purchase & warranty's: removing the block clears it with the rest.
    cleared = await alice.ok("DELETE", f"/api/things/{kettle['id']}/builtin/purchase")
    assert cleared["link"] is None


async def test_links_come_back_from_an_export(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    class_id, field_id = await _class_with_link(alice)
    builtin = await alice.ok(
        "PUT", "/api/classes/builtin/purchase", {"fields": [{"name": "Manual", "type": "url"}]}
    )
    (manual,) = builtin["custom_fields"]
    await alice.thing(
        "Lens",
        link=GOOD,
        class_ids=[class_id],
        field_values=[
            {"field_id": field_id, "value": "https://example.com/datasheet.pdf"},
            {"field_id": manual["id"], "value": "http://example.com/manual"},
        ],
    )
    export = await fetch_export(alice)
    assert export.thing("Lens")["link"] == GOOD
    assert [f["type"] for f in export.class_named("Lens")["fields"]] == ["url"]

    done = await import_own(api_database, bob, export.raw)

    assert done["status"] == "done"
    lens = (await things_by_name(bob))["Lens"]
    assert lens["link"] == GOOD
    (applied,) = lens["applied_classes"]
    assert [(f["name"], f["type"], f["value"]) for f in applied["fields"]] == [
        ("Datasheet", "url", "https://example.com/datasheet.pdf")
    ]
    assert [(f["name"], f["type"], f["value"]) for f in lens["builtin_fields"]["purchase"]] == [
        ("Manual", "url", "http://example.com/manual")
    ]


async def test_an_export_from_anyone_brings_no_link_a_click_could_run(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Lens",
                "link": "javascript:alert(1)",
                "classes": ["c1"],
                "values": [{"field": "f1", "text": "data:text/html,<b>hi</b>"}],
            },
            {
                "id": "t2",
                "name": "Cap",
                "link": GOOD,
                "classes": ["c1"],
                "values": [{"field": "f1", "text": GOOD}],
            },
        ],
        classes=[
            {
                "id": "c1",
                "name": "Lens",
                "fields": [{"id": "f1", "name": "Datasheet", "type": "url"}],
            }
        ],
    )

    done = await import_own(api_database, bob, data)

    assert done["status"] == "done"
    things = await things_by_name(bob)
    assert things["Lens"]["link"] is None
    assert things["Lens"]["applied_classes"][0]["fields"][0]["value"] is None
    assert things["Cap"]["link"] == GOOD
    assert things["Cap"]["applied_classes"][0]["fields"][0]["value"] == GOOD
