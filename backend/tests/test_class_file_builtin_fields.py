"""Classes → Export and Import: the fields a workspace added to the built-in classes.

With the built-in classes (Export's ``builtin_order``), the file carries the
custom fields each built-in class has in the workspace, written as a class's
are, beside the order of the class's fields. Import shows each one as here
(the class has a field of its key and type), new (Add or Skip) or a clash
(Skip only, with why), adds the chosen ones in the import's transaction and
then applies the order to the fields the class has. Every test runs on a
SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL
database.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _code(body: dict) -> str | None:
    detail = body.get("detail")
    return detail.get("code") if isinstance(detail, dict) else None


async def _builtin(owner) -> dict:
    """Each built-in class's custom fields as the class editor shows them, and
    its order with each custom field by name, no ids."""

    items = (await owner.ok("GET", "/api/classes/builtin"))["items"]
    out = {}
    for block in items:
        names = {item["id"]: item["name"] for item in block["custom_fields"]}
        out[block["key"]] = {
            "fields": [
                {
                    "name": item["name"],
                    "type": item["type"],
                    "unit": item["unit"],
                    "required": item["required"],
                    "default": item["default"],
                    "follows": item["follows"]["name"] if item["follows"] else None,
                }
                for item in block["custom_fields"]
            ],
            "order": [names.get(entry, entry) for entry in block["order"]],
        }
    return out


async def _classes(owner) -> list[dict]:
    items = (await owner.ok("GET", "/api/classes"))["items"]
    return [
        {
            "name": cls["name"],
            "fields": [
                (item["name"], item["follows"]["name"] if item["follows"] else None)
                for item in cls["fields"]
            ],
        }
        for cls in items
    ]


async def _catalog(owner) -> dict:
    """Phone and Server, and both built-in classes with fields added: a
    default, a unit and required, a field following a built-in field, one
    following a class's field and one following another built-in class's
    custom field; Server's Tint follows Details' Colour."""

    phone = await owner.ok(
        "POST",
        "/api/classes",
        {"name": "Phone", "fields": [{"name": "Price", "type": "number", "unit": "€"}]},
    )
    details = await owner.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "fields": [
                {"name": "Colour", "type": "text", "default": "red"},
                {"name": "Weight", "type": "number", "unit": "kg", "required": True},
            ],
            "order": ["serial_number", 0, "quantity", "manufacturer", "model", 1],
        },
    )
    colour = details["custom_fields"][0]["id"]
    await owner.edit_class_ok(
        "/api/classes/builtin/purchase",
        {
            "fields": [
                {"name": "Paid again", "type": "number", "follows": {"column": "price"}},
                {
                    "name": "Phone price",
                    "type": "number",
                    "follows": {"field_id": phone["fields"][0]["id"]},
                },
                {"name": "Same colour", "type": "text", "follows": {"field_id": colour}},
                {"name": "Receipt", "type": "url"},
            ]
        },
    )
    server = await owner.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [{"name": "Tint", "type": "text", "follows": {"field_id": colour}}],
        },
    )
    return {"phone": phone, "server": server}


BUILTIN = [
    {
        "block": "details",
        "fields": [
            {"key": "colour", "name": "Colour", "type": "text", "default": "red"},
            {"key": "weight", "name": "Weight", "type": "number", "unit": "kg", "required": True},
        ],
        "order": ["serial", "colour", "quantity", "maker", "model", "weight"],
    },
    {
        "block": "purchase",
        "fields": [
            {
                "key": "paid_again",
                "name": "Paid again",
                "type": "number",
                "follows": "purchase.price",
            },
            {
                "key": "phone_price",
                "name": "Phone price",
                "type": "number",
                "follows": "phone.price",
            },
            {
                "key": "same_colour",
                "name": "Same colour",
                "type": "text",
                "follows": "details.colour",
            },
            {"key": "receipt", "name": "Receipt", "type": "url"},
        ],
        "order": [
            "bought",
            "warranty",
            "shop",
            "link",
            "price",
            "paid_again",
            "phone_price",
            "same_colour",
            "receipt",
        ],
    },
]


async def test_export_writes_the_fields_added_to_the_built_in_classes_beside_their_order(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    made = await _catalog(alice)

    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    # A version 1 reader refuses a key it does not know: version 2 says so by name.
    assert file["version"] == 2
    assert file["builtin"] == BUILTIN
    server = next(cls for cls in file["classes"] if cls["key"] == "server")
    assert server["fields"] == [
        {"key": "tint", "name": "Tint", "type": "text", "follows": "details.colour"}
    ]

    # Without the built-in classes: neither their fields nor version 2.
    plain = await alice.ok("GET", "/api/classes/export")
    assert (plain["version"], "builtin" in plain) == (1, False)

    # Server alone: Phone comes along only when the built-in classes do
    # (Purchase's Phone price follows Phone's Price).
    alone = await alice.ok("GET", f"/api/classes/export?class_id={made['server']['id']}")
    assert [cls["key"] for cls in alone["classes"]] == ["server"]
    both = await alice.ok(
        "GET", f"/api/classes/export?class_id={made['server']['id']}&builtin_order=true"
    )
    assert [cls["key"] for cls in both["classes"]] == ["phone", "server"]
    assert both["builtin"] == BUILTIN


async def test_imported_into_an_empty_workspace_the_built_in_classes_come_out_the_same(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")

    bob = await member(api_database, "bob")
    preview = await bob.ok("POST", "/api/classes/import/preview", {"file": file})
    assert [
        (
            entry["block"],
            [(item["key"], item["state"]) for item in entry["fields"]],
            entry["unknown"],
        )
        for entry in preview["builtin"]
    ] == [
        ("details", [("colour", "new"), ("weight", "new")], []),
        (
            "purchase",
            [
                ("paid_again", "new"),
                ("phone_price", "new"),
                ("same_colour", "new"),
                ("receipt", "new"),
            ],
            [],
        ),
    ]
    done = await bob.ok("POST", "/api/classes/import", {"file": file})
    assert [(item["block"], item["key"]) for item in done["added_fields"]] == [
        ("details", "colour"),
        ("details", "weight"),
        ("purchase", "paid_again"),
        ("purchase", "phone_price"),
        ("purchase", "same_colour"),
        ("purchase", "receipt"),
    ]

    assert await _builtin(bob) == await _builtin(alice)
    assert await _classes(bob) == await _classes(alice)
    assert await bob.ok("GET", "/api/classes/export", builtin_order="true") == file


async def _carol(api_database):
    """A workspace with some of the file's fields: Details' Colour as its own
    (another default), Purchase's Receipt as a number, and Details' Owner,
    which the file has not."""

    carol = await member(api_database, "carol")
    await carol.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "fields": [
                {"name": "Owner", "type": "text"},
                {"name": "colour", "type": "text", "default": "blue"},
            ]
        },
    )
    await carol.edit_class_ok(
        "/api/classes/builtin/purchase", {"fields": [{"name": "Receipt", "type": "number"}]}
    )
    return carol


async def test_the_preview_shows_each_built_in_field_as_here_new_or_a_clash(api_database) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    carol = await _carol(api_database)

    preview = await carol.ok("POST", "/api/classes/import/preview", {"file": file})
    states = {
        entry["block"]: [(item["name"], item["state"], item["reason"]) for item in entry["fields"]]
        for entry in preview["builtin"]
    }
    assert states == {
        "details": [("Colour", "here", None), ("Weight", "new", None)],
        "purchase": [
            ("Paid again", "new", None),
            ("Phone price", "new", None),
            ("Same colour", "new", None),
            ("Receipt", "clash", "Purchase & warranty has a number field Receipt"),
        ],
    }

    # A field of the class's own fields' names cannot be added either.
    hand = {
        "kind": "classes",
        "version": 2,
        "builtin": [
            {
                "block": "purchase",
                "fields": [
                    {"name": "Shop", "type": "text"},
                    {"name": "Price", "type": "text"},
                    {"name": "Currency", "type": "text"},
                ],
                "order": [],
            }
        ],
    }
    preview = await carol.ok("POST", "/api/classes/import/preview", {"file": hand})
    assert [
        (item["name"], item["state"], item["reason"]) for item in preview["builtin"][0]["fields"]
    ] == [
        ("Shop", "here", None),
        ("Price", "clash", "Purchase & warranty has a field of its own named Price, a price"),
        ("Currency", "clash", "Currency goes with the price: no field takes its name"),
    ]


async def test_import_adds_the_new_fields_not_skipped_then_sets_the_order(api_database) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    carol = await _carol(api_database)

    done = await carol.ok(
        "POST",
        "/api/classes/import",
        {
            "file": file,
            "builtin_fields": {"purchase": {"paid_again": "skip"}, "details": {"weight": "add"}},
        },
    )
    assert [(item["block"], item["name"]) for item in done["added_fields"]] == [
        ("details", "Weight"),
        ("purchase", "Phone price"),
        ("purchase", "Same colour"),
    ]

    built = await _builtin(carol)
    # Colour and Receipt stay hers; Owner, which the file has not, goes last.
    assert built["details"] == {
        "fields": [
            {
                "name": "Owner",
                "type": "text",
                "unit": None,
                "required": False,
                "default": None,
                "follows": None,
            },
            {
                "name": "colour",
                "type": "text",
                "unit": None,
                "required": False,
                "default": "blue",
                "follows": None,
            },
            {
                "name": "Weight",
                "type": "number",
                "unit": "kg",
                "required": True,
                "default": None,
                "follows": None,
            },
        ],
        "order": [
            "serial_number",
            "colour",
            "quantity",
            "manufacturer",
            "model",
            "Weight",
            "Owner",
        ],
    }
    assert [item["name"] for item in built["purchase"]["fields"]] == [
        "Receipt",
        "Phone price",
        "Same colour",
    ]
    assert built["purchase"]["fields"][0]["type"] == "number"
    # Paid again was skipped: the order goes on without it.
    assert built["purchase"]["order"] == [
        "purchased_at",
        "warranty_until",
        "vendor",
        "link",
        "price",
        "Phone price",
        "Same colour",
        "Receipt",
    ]
    # Server's Tint follows the Colour carol had already.
    server = next(cls for cls in await _classes(carol) if cls["name"] == "Server")
    assert server["fields"] == [("Tint", "Details → colour")]


async def test_without_the_order_the_added_fields_go_last(api_database) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    carol = await _carol(api_database)

    await carol.ok("POST", "/api/classes/import", {"file": file, "builtin_order": False})
    assert (await _builtin(carol))["details"]["order"] == [
        "quantity",
        "manufacturer",
        "model",
        "serial_number",
        "Owner",
        "colour",
        "Weight",
    ]


async def test_a_field_following_a_skipped_one_is_refused_and_nothing_is_saved(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    bob = await member(api_database, "bob")
    before = await _builtin(bob)

    status, body, _ = await bob.call(
        "POST",
        "/api/classes/import",
        {"file": file, "builtin_fields": {"details": {"colour": "skip"}}},
    )
    assert (status, _code(body)) == (422, "class.file_reference_invalid")
    assert "Details → Colour is skipped" in body["detail"]["message"]
    assert await _builtin(bob) == before
    assert await _classes(bob) == []


async def test_add_for_a_field_that_cannot_be_added_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    await _catalog(alice)
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    carol = await _carol(api_database)
    before = await _builtin(carol)

    status, body, _ = await carol.call(
        "POST",
        "/api/classes/import",
        {"file": file, "builtin_fields": {"purchase": {"receipt": "add"}}},
    )
    assert (status, _code(body)) == (409, "class.stale")
    assert "Receipt" in body["detail"]["params"]["fields"]
    assert await _builtin(carol) == before

    # A choice for a field the file has not is the request's mistake.
    status, body, _ = await carol.call(
        "POST",
        "/api/classes/import",
        {"file": file, "builtin_fields": {"details": {"shoe_size": "add"}}},
    )
    assert status == 422 and "shoe_size" in str(body)


async def test_a_built_in_class_holds_no_slot(api_database) -> None:
    bob = await member(api_database, "bob")
    file = {
        "kind": "classes",
        "version": 2,
        "builtin": [
            {"block": "details", "fields": [{"name": "Parts", "type": "item"}], "order": []}
        ],
    }
    status, body, _ = await bob.call("POST", "/api/classes/import/preview", {"file": file})
    assert status == 422 and "a built-in class has no slots" in str(body)


async def test_a_built_in_class_takes_no_more_new_fields_than_it_holds(api_database) -> None:
    """A new field past what the built-in class takes (64: its fields and the
    new ones before it) is a clash: imported, the class could not be saved
    again, nor its export be read back."""

    dave = await member(api_database, "dave")
    await dave.edit_class_ok(
        "/api/classes/builtin/details",
        {"fields": [{"name": f"Spec {n}", "type": "text"} for n in range(62)]},
    )
    file = {
        "kind": "classes",
        "version": 2,
        "builtin": [
            {
                "block": "details",
                "fields": [{"name": f"Extra {n}", "type": "text"} for n in range(4)],
                "order": [],
            }
        ],
    }
    preview = await dave.ok("POST", "/api/classes/import/preview", {"file": file})
    full = "Details takes 64 fields at most: it is full before this one"
    assert [
        (item["name"], item["state"], item["reason"]) for item in preview["builtin"][0]["fields"]
    ] == [
        ("Extra 0", "new", None),
        ("Extra 1", "new", None),
        ("Extra 2", "clash", full),
        ("Extra 3", "clash", full),
    ]

    # Add for one past it is refused, and nothing is saved.
    status, body, _ = await dave.call(
        "POST",
        "/api/classes/import",
        {"file": file, "builtin_fields": {"details": {"extra_3": "add"}}},
    )
    assert (status, _code(body)) == (409, "class.stale")

    imported = await dave.ok("POST", "/api/classes/import", {"file": file})
    assert [item["name"] for item in imported["added_fields"]] == ["Extra 0", "Extra 1"]
    items = (await dave.ok("GET", "/api/classes/builtin"))["items"]
    details = next(item for item in items if item["key"] == "details")
    assert len(details["custom_fields"]) == 64

    # The class saves again as it is, and its export reads back.
    await dave.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "fields": [
                {"id": item["id"], "name": item["name"], "type": item["type"]}
                for item in details["custom_fields"]
            ]
        },
    )
    again = await dave.ok("GET", "/api/classes/export", builtin_order="true")
    await dave.ok("POST", "/api/classes/import/preview", {"file": again})
