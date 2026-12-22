"""A workspace with one of everything a whole-workspace export carries, made
through the API as its owner would."""

from __future__ import annotations

from tests.files_support import PDF, image_bytes
from tests.things_support import Member


def field_id(cls: dict, name: str) -> str:
    return next(item["id"] for item in cls["fields"] if item["name"] == name)


async def _classes(alice: Member) -> dict[str, dict]:
    made: dict[str, dict] = {}

    async def make(name: str, fields: list[dict], **more) -> dict:
        made[name] = await alice.ok(
            "POST", "/api/classes", {"name": name, "fields": fields, **more}
        )
        return made[name]

    storage = await make(
        "Storage", [{"name": "Capacity", "type": "number", "unit": "TB", "default": "2"}]
    )
    await make(
        "SSD",
        [{"name": "Endurance", "type": "number", "unit": "TBW"}],
        parent_id=storage["id"],
        name_template="{maker} {capacity} SSD",
        counted=True,
    )
    await make(
        "Rig",
        [
            {"name": "Hostname", "type": "text", "required": True},
            {"name": "Bays", "type": "item", "max": 4, "accepts_class_ids": [storage["id"]]},
            {"name": "Cost", "type": "number", "follows": {"column": "price"}},
            {"name": "Room", "type": "choice", "options": ["Attic", "Cellar"], "default": "Attic"},
            {"name": "Watched", "type": "boolean", "default": "true"},
        ],
        description="Rack\nand stack",
    )
    # A link to a field of another class.
    await make(
        "Label",
        [
            {
                "name": "Printed name",
                "type": "text",
                "follows": {"field_id": field_id(made["Rig"], "Hostname")},
            },
        ],
    )
    await make("Seldom", [{"name": "Colour", "type": "text", "default": "black"}])
    await make("Dropped", [{"name": "Remark", "type": "text"}])
    return made


async def rich_workspace(alice: Member) -> dict[str, dict]:
    """The workspace, its classes and Things by name."""

    made = await _classes(alice)
    rig, label = made["Rig"], made["Label"]
    await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": ["model"],
            "fields": [{"name": "Shelf", "type": "text", "default": "top"}],
        },
    )
    house = await alice.thing("House", asset_id=5)
    both = [rig["id"], label["id"]]
    server = await alice.thing(
        "Server",
        parent_id=house["id"],
        class_ids=both,
        manufacturer="Dell",
        notes="Рядок 1\nрядок 2",
        tags=["rack", "lab"],
        price="100.00",
        currency="EUR",
        purchased_at="2026-05-01",
        vendor="NewShop",
        warranty_until="2028-05-01",
        field_values=[{"field_id": field_id(rig, "Hostname"), "value": "eva-01"}],
    )
    # Its cost and printed name were typed by hand: they follow no more.
    loner = await alice.thing(
        "Loner",
        class_ids=both,
        price="50.00",
        currency="EUR",
        field_values=[{"field_id": field_id(rig, "Hostname"), "value": "eva-02"}],
    )
    await alice.ok(
        "PUT",
        f"/api/things/{loner['id']}/fields",
        {
            "values": [
                {"field_id": field_id(rig, "Cost"), "value": "7"},
                {"field_id": field_id(label, "Printed name"), "value": "mine"},
            ]
        },
    )
    await alice.thing(
        None,
        parent_id=server["id"],
        slot_field_id=field_id(rig, "Bays"),
        class_ids=[made["SSD"]["id"]],
        manufacturer="Samsung",
    )
    await alice.ok(
        "PUT",
        f"/api/things/{server['id']}/slots/{field_id(rig, 'Bays')}",
        {"min": 1, "max": 12},
    )
    old = await alice.thing(
        "Old",
        class_ids=[made["Dropped"]["id"]],
        field_values=[{"field_id": field_id(made["Dropped"], "Remark"), "value": "kept"}],
    )
    await alice.ok("DELETE", f"/api/things/{old['id']}/classes/{made['Dropped']['id']}")
    await alice.upload(f"/api/things/{server['id']}/photos", image_bytes(), "front.png")
    await alice.upload(f"/api/things/{server['id']}/documents", PDF, "manual.pdf", kind="manual")
    status, receipt = await alice.upload(
        f"/api/things/{server['id']}/documents", PDF + b"\n", "чек.pdf", kind="receipt"
    )
    assert status == 201, receipt
    await alice.ok(
        "POST",
        f"/api/things/{server['id']}/purchases",
        {
            "quantity": 2,
            "total": "30.00",
            "currency": "EUR",
            "purchased_at": "2026-01-01",
            "vendor": "OldShop",
            "receipt_file_id": receipt["id"],
        },
    )
    # The purchase it shows keeps being that one whatever its day becomes.
    await alice.ok("PATCH", f"/api/things/{server['id']}", {"purchased_at": "2025-05-01"})
    await alice.ok(
        "POST",
        f"/api/things/{server['id']}/maintenance",
        {
            "title": "Dust",
            "scheduled_on": "2026-06-01",
            "cost": "5.50",
            "currency": "EUR",
            "repeat": {"every": 6, "unit": "month", "anchor": "done"},
        },
    )
    await alice.ok(
        "POST", "/api/maintenance/rules", {"name": "Quiet", "q": "class:rig", "muted": True}
    )
    tags = {tag["name"]: tag["id"] for tag in await alice.ok("GET", "/api/things/tags")}
    await alice.ok(
        "PATCH",
        f"/api/things/tags/{tags['lab']}",
        {"parent_id": tags["rack"], "color": "blue", "icon": "tag"},
    )
    await alice.ok("POST", "/api/things/tags", {"name": "someday", "color": "green"})
    await alice.ok(
        "POST",
        "/api/lists",
        {
            "kind": "dynamic",
            "name": "Rigs",
            "q": "class:rig",
            "place_id": house["id"],
            "view": "table",
            "columns": ["name", "price", "rig.hostname"],
            "pins": ["price"],
            "sort": "field",
            "sort_field": "rig.hostname",
            "direction": "desc",
            "description": "Two\nlines",
        },
    )
    picked = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Picked"})
    await alice.ok(
        "POST", f"/api/lists/{picked['id']}/items", {"thing_id": server["id"], "note": "first"}
    )
    me = await alice.ok("GET", "/api/auth/me")
    await alice.ok(
        "PUT",
        f"/api/workspaces/{me['workspaces'][0]['id']}/default-classes",
        {"class_ids": [label["id"], rig["id"]]},
    )
    return {**made, "House": house, "Server": server, "Loner": loner, "Old": old}
