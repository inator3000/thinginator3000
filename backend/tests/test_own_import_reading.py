"""What an edited Thinginator export is read as: each thing that does not fit
the contract, one by one, against the bounds the API itself holds to. What a
real export brings is in ``test_own_import_api``."""

from __future__ import annotations

import io
import json
import zipfile
from uuid import uuid4

import pytest
from sqlalchemy import select

from db.models import ClassField, Thing, ThingSlotOverride
from tests.export_support import (
    events_of,
    import_own,
    own_zip,
    things_by_name,
    upload_own,
    warning_counts,
)
from tests.files_support import PDF, image_bytes
from tests.homebox_support import run_queued_import
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _raw_zip(entries: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return out.getvalue()


_MANIFEST = json.dumps(
    {"format": "thinginator-export", "version": 1, "export_id": str(uuid4())}
).encode()


@pytest.mark.parametrize(
    "entries",
    [
        {"things.json": b"{}"},
        {"manifest.json": _MANIFEST},
        {"manifest.json": b"[]", "things.json": b"{}"},
        {"manifest.json": _MANIFEST, "things.json": b"[]"},
        {"manifest.json": _MANIFEST, "things.json": b"not json"},
    ],
    ids=["no-manifest", "no-things", "manifest-a-list", "things-a-list", "things-not-json"],
)
async def test_an_archive_without_both_files_as_objects_is_refused(
    api_database, storage, entries
) -> None:
    bob = await member(api_database, "bob")

    status, body = await upload_own(bob, _raw_zip(entries))

    assert status == 422
    assert body["detail"]["code"] == "import.invalid_archive"
    assert "not a Thinginator export" in body["detail"]["message"]


@pytest.mark.parametrize("sections", [{"classes": 5}, {"builtin": "x"}, {"builtin": [1]}])
async def test_sections_of_the_wrong_shape_count_as_empty(api_database, storage, sections) -> None:
    bob = await member(api_database, "bob")
    document = {"classes": [], "builtin": {}, "things": [{"id": "t1", "name": "Lamp"}], **sections}
    data = _raw_zip({"manifest.json": _MANIFEST, "things.json": json.dumps(document).encode()})

    done = await import_own(api_database, bob, data)

    assert done["status"] == "done"
    assert list(await things_by_name(bob)) == ["Lamp"]
    assert (await bob.ok("GET", "/api/classes"))["items"] == []


async def test_the_preview_names_when_and_by_what_version_it_was_exported(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")

    _status, named = await upload_own(
        bob,
        own_zip(
            [],
            manifest={"exported_at": "2026-11-01T10:00:00+00:00", "app_version": "1.2.3+4.gabc"},
        ),
    )
    assert named["preview"]["exported_at"] == "2026-11-01T10:00:00+00:00"
    assert named["preview"]["app_version"] == "1.2.3+4.gabc"
    await bob.ok("DELETE", f"/api/imports/{named['id']}")

    _status, long = await upload_own(
        bob, own_zip([], manifest={"exported_at": "x" * 65, "app_version": "y" * 65})
    )
    assert long["preview"]["exported_at"] == "x" * 64
    assert long["preview"]["app_version"] == "y" * 64
    await bob.ok("DELETE", f"/api/imports/{long['id']}")

    _status, odd = await upload_own(
        bob, own_zip([], manifest={"exported_at": 5, "app_version": []})
    )
    assert odd["preview"]["exported_at"] is None and odd["preview"]["app_version"] is None


async def test_things_remember_which_export_they_came_from(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    first, second = str(uuid4()), str(uuid4())

    await import_own(
        api_database,
        bob,
        own_zip([{"id": "t1", "name": "From one"}], manifest={"export_id": first}),
    )
    # The same local id in another export is another Thing.
    await import_own(
        api_database,
        bob,
        own_zip([{"id": "t1", "name": "From two"}], manifest={"export_id": second}),
    )

    async with api_database.session_factory() as db:
        refs = set((await db.execute(select(Thing.import_ref))).scalars())
    assert refs == {f"thinginator:{first}:t1", f"thinginator:{second}:t1"}


async def test_a_class_is_cut_to_what_the_api_lets_a_class_hold(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    classes = [
        {
            "id": "c1",
            "name": "к" * 121,
            "description": "о" * 2001,
            "fields": [
                {"id": "f1", "name": "п" * 81, "type": "number", "unit": "u" * 17},
                {"id": "f2", "name": "Text", "type": "text", "unit": "kg", "required": "yes"},
                {"id": "f3", "name": "Must", "type": "text", "required": True},
            ],
        }
    ]

    done = await import_own(api_database, bob, own_zip([], classes=classes))

    assert done["status"] == "done"
    assert warning_counts(done["preview"]["warnings"]) == {"text_shortened": 4}
    row = (await bob.ok("GET", "/api/classes"))["items"][0]
    assert row["name"] == "к" * 120 and row["description"] == "о" * 2000
    named = {item["name"]: item for item in row["fields"]}
    assert named["п" * 80]["unit"] == "u" * 16
    # A unit is a number's, and only true is required.
    assert named["Text"]["unit"] is None and named["Text"]["required"] is False
    assert named["Must"]["required"] is True
    await _saved_back(bob, row)


async def _saved_back(owner, row: dict) -> None:
    await owner.edit_class_ok(
        f"/api/classes/{row['id']}",
        {
            "name": row["name"],
            "description": row["description"],
            "fields": [
                {
                    "id": field["id"],
                    "name": field["name"],
                    "type": field["type"],
                    "unit": field["unit"],
                    "required": field["required"],
                    "min": field["min"],
                    "max": field["max"],
                }
                for field in row["fields"]
            ],
        },
    )


async def test_a_class_keeps_its_first_64_fields_and_one_of_a_name(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    fields = [{"id": f"f{n}", "name": f"Поле {n}", "type": "text"} for n in range(65)]
    fields.insert(1, {"id": "again", "name": "ПОЛЕ 0", "type": "text"})
    fields.insert(2, {"id": "f0", "name": "Same id", "type": "text"})
    fields.insert(3, {"id": "blank", "name": "  ", "type": "text"})
    fields.insert(4, {"id": "odd", "name": "Odd", "type": "formula"})
    fields.insert(5, {"id": "listed", "name": "Listed", "type": ["text"]})
    fields.insert(6, {"id": ["bad"], "name": "Bad id", "type": "text"})

    done = await import_own(
        api_database, bob, own_zip([], classes=[{"id": "c1", "name": "Багато", "fields": fields}])
    )

    assert warning_counts(done["preview"]["warnings"]) == {"field_left_out": 7}
    row = (await bob.ok("GET", "/api/classes"))["items"][0]
    assert [item["name"] for item in row["fields"]] == [f"Поле {n}" for n in range(64)]
    await _saved_back(bob, row)


async def test_classes_named_twice_or_past_500_are_left_out(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    classes = [{"id": f"c{n}", "name": f"Клас {n}"} for n in range(501)]
    classes.insert(1, {"id": "again", "name": "КЛАС 0"})
    classes.insert(2, {"id": "c0", "name": "Same id"})
    classes.insert(3, {"id": "blank", "name": " "})
    classes.insert(4, {"id": ["bad"], "name": "Bad id"})

    status, preview = await upload_own(bob, own_zip([], classes=classes))

    assert status == 201
    assert warning_counts(preview["preview"]["warnings"]) == {"class_left_out": 5}
    assert [row["name"] for row in preview["preview"]["classes"]] == [
        f"Клас {n}" for n in range(500)
    ]


async def test_a_slot_field_is_held_to_the_bounds_of_a_slot(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    fields = [
        {"id": "plain", "name": "plain", "type": "item"},
        {"id": "highest", "name": "highest", "type": "item", "min": 100, "max": 1000},
        {"id": "too_many", "name": "too_many", "type": "item", "min": 101, "max": 1001},
        {"id": "no_room", "name": "no_room", "type": "item", "max": 0},
        {"id": "exact", "name": "exact", "type": "item", "min": 5, "max": 5},
        {"id": "crossed", "name": "crossed", "type": "item", "min": 5, "max": 2},
        {"id": "yes", "name": "yes", "type": "item", "min": True, "max": True},
        {"id": "lowest", "name": "lowest", "type": "item", "min": 0, "max": 1},
    ]

    await import_own(
        api_database, bob, own_zip([], classes=[{"id": "c1", "name": "Слоти", "fields": fields}])
    )

    row = (await bob.ok("GET", "/api/classes"))["items"][0]
    assert {item["name"]: (item["min"], item["max"]) for item in row["fields"]} == {
        "plain": (0, None),
        "highest": (100, 1000),
        "too_many": (0, None),
        "no_room": (0, None),
        "exact": (5, 5),
        "crossed": (5, None),
        "yes": (0, None),
        "lowest": (0, 1),
    }
    await _saved_back(bob, row)


_SLOTTED = [
    {
        "id": "c1",
        "name": "Стійка",
        "fields": [
            {"id": "f1", "name": "Диски", "type": "item"},
            {"id": "f2", "name": "Плати", "type": "item"},
            {"id": "f3", "name": "Кабелі", "type": "item"},
            {"id": "f4", "name": "Вентилятори", "type": "item"},
            {"id": "f5", "name": "Назва", "type": "text"},
        ],
    },
    {"id": "c2", "name": "Інше", "fields": [{"id": "f9", "name": "Гнізда", "type": "item"}]},
]


async def test_a_things_own_slot_limits_are_read_one_by_one(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    good = {
        "lowest": {"min": 0, "max": 1},
        "no_top": {"min": 100},
        "highest": {"min": 100, "max": 1000},
        "exact": {"min": 2, "max": 2},
    }
    bad = {
        "true_min": {"min": True},
        "no_min": {"max": 2},
        "min_high": {"min": 101},
        "max_high": {"min": 1, "max": 1001},
        "max_zero": {"min": 1, "max": 0},
        "max_text": {"min": 1, "max": "x"},
        "crossed": {"min": 5, "max": 2},
    }
    fields = [{"id": name, "name": name, "type": "item"} for name in (*good, *bad)]
    fields.append({"id": "text", "name": "text", "type": "text"})
    limits = [{"field": name, **limit} for name, limit in {**good, **bad}.items()]
    limits += [
        {"field": "lowest", "min": 3, "max": 4},
        {"field": "text", "min": 0, "max": 1},
        {"field": "nope", "min": 0, "max": 1},
        {"field": ["lowest"], "min": 0, "max": 1},
    ]
    thing = {"id": "t1", "name": "Rack", "classes": ["c1"], "slot_limits": limits}
    classes = [{"id": "c1", "name": "Слоти", "fields": fields}]

    done = await import_own(api_database, bob, own_zip([thing], classes=classes))

    assert warning_counts(done["preview"]["warnings"]) == {"value_left_out": 11}
    rack = (await things_by_name(bob))["Rack"]
    slots = {
        item["name"]: item["slot"]
        for item in rack["applied_classes"][0]["fields"]
        if item["type"] == "item"
    }
    assert {name for name, slot in slots.items() if slot["overridden"]} == set(good)
    for name, limit in good.items():
        assert (slots[name]["min"], slots[name]["max"]) == (limit["min"], limit.get("max"))


async def test_a_limit_on_a_class_the_thing_does_not_carry_is_said_and_dropped(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    things = [
        {
            "id": "t1",
            "name": "Rack",
            "classes": ["c1"],
            "slot_limits": [{"field": "f9", "min": 1, "max": 2}],
        }
    ]

    done = await import_own(api_database, bob, own_zip(things, classes=_SLOTTED))

    assert [item["message"] for item in done["result"]["warnings"]] == [
        "Rack: 1 of its values left out"
    ]
    async with api_database.session_factory() as db:
        assert (await db.execute(select(ThingSlotOverride))).scalars().all() == []


async def test_a_thing_goes_in_a_slot_only_when_it_fits(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = [
        {
            "id": "t1",
            "name": "Rack",
            "classes": ["c1"],
            "slot_limits": [{"field": "f1", "min": 0, "max": 1}],
        },
        {"id": "t2", "parent": "t1", "name": "First in", "slot": "f1"},
        {"id": "t3", "parent": "t1", "name": "No room left", "slot": "f1"},
        # No limit at all on this one.
        {"id": "t4", "parent": "t1", "name": "Free one", "slot": "f2"},
        {"id": "t5", "parent": "t1", "name": "Free two", "slot": "f2"},
        {"id": "t6", "parent": "t1", "name": "In a text field", "slot": "f5"},
        {"id": "t7", "parent": "t1", "name": "Of no field", "slot": "nope"},
        {"id": "t8", "parent": "t1", "name": "Of another class", "slot": "f9"},
        {"id": "t9", "name": "At the top", "slot": "f1"},
        {"id": "t10", "parent": "t1", "name": "Just inside"},
    ]

    done = await import_own(api_database, bob, own_zip(things, classes=_SLOTTED))

    after = await things_by_name(bob)
    slotted = {name: (thing["slot"] or {}).get("field_name") for name, thing in after.items()}
    assert slotted == {
        "Rack": None,
        "First in": "Диски",
        "No room left": None,
        "Free one": "Плати",
        "Free two": "Плати",
        "In a text field": None,
        "Of no field": None,
        "Of another class": None,
        "At the top": None,
        "Just inside": None,
    }
    # Each is still inside what held it, and each that lost a slot is named.
    assert after["No room left"]["parent_id"] == after["Rack"]["id"]
    assert sorted(item["message"] for item in done["result"]["warnings"]) == sorted(
        f"{name}: not put in its slot, it does not fit here"
        for name in (
            "No room left",
            "In a text field",
            "Of no field",
            "Of another class",
            "At the top",
        )
    )


async def test_each_slot_has_its_own_room(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    classes = [
        {
            "id": "c1",
            "name": "Two slots",
            "fields": [
                {"id": "f1", "name": "Left", "type": "item", "max": 1},
                {"id": "f2", "name": "Right", "type": "item", "max": 1},
            ],
        }
    ]
    things = [
        {"id": "t1", "name": "Rack", "classes": ["c1"]},
        {"id": "t2", "parent": "t1", "name": "In left", "slot": "f1"},
        {"id": "t3", "parent": "t1", "name": "In right", "slot": "f2"},
    ]

    done = await import_own(api_database, bob, own_zip(things, classes=classes))

    assert done["result"]["warnings"] == []
    after = await things_by_name(bob)
    assert after["In left"]["slot"]["field_name"] == "Left"
    assert after["In right"]["slot"]["field_name"] == "Right"


async def test_a_class_named_like_a_block_is_not_that_block(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    await bob.edit_class_ok(
        "/api/classes/builtin/details",
        {"hidden_fields": [], "fields": [{"name": "Вага", "type": "number"}]},
    )
    classes = [
        {"id": "c1", "name": "Details", "fields": [{"id": "f1", "name": "Вага", "type": "number"}]}
    ]
    thing = {
        "id": "t1",
        "name": "Lamp",
        "classes": ["c1"],
        "values": [{"field": "f1", "number": 3}],
    }

    status, preview = await upload_own(bob, own_zip([thing], classes=classes))

    assert status == 201
    # ``details`` is the built-in section in the search: the class comes under the next name.
    assert preview["preview"]["classes"] == [
        {"exported_name": "Details", "name": "Details (2)", "matched": False}
    ]
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["result"]["classes_created"] == 1
    after = (await things_by_name(bob))["Lamp"]
    assert after["applied_classes"][0]["name"] == "Details (2)"
    assert after["applied_classes"][0]["fields"][0]["value"] == "3"


async def test_dates_stay_inside_what_a_thing_can_be_saved_with(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = [
        {"id": "t1", "name": "Latest", "warranty_until": "9999-12-30"},
        {"id": "t2", "name": "Past it", "warranty_until": "9999-12-31"},
    ]

    done = await import_own(api_database, bob, own_zip(things))

    assert warning_counts(done["preview"]["warnings"]) == {"detail_left_out": 1}
    after = await things_by_name(bob)
    assert after["Latest"]["warranty_until"] == "9999-12-30"
    assert after["Past it"]["warranty_until"] is None
    await bob.ok("PATCH", f"/api/things/{after['Latest']['id']}", {"warranty_until": "9999-12-30"})


async def test_a_thing_keeps_its_first_16_classes_and_128_values(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    classes = [
        {
            "id": f"c{n}",
            "name": f"Клас {n}",
            "fields": [{"id": f"c{n}f{m}", "name": f"Поле {m}", "type": "text"} for m in range(9)],
        }
        for n in range(17)
    ]
    # Sixteen classes of nine fields are 144 fields to fill.
    values = [{"field": f"c{n}f{m}", "text": f"{n}/{m}"} for n in range(16) for m in range(9)]
    thing = {
        "id": "t1",
        "name": "Lamp",
        # A class named twice does not take a place of the sixteen.
        "classes": ["c0", "c0", *(row["id"] for row in classes[1:]), "nope", ["c1"], 7],
        "values": values,
    }

    done = await import_own(api_database, bob, own_zip([thing], classes=classes))

    assert warning_counts(done["preview"]["warnings"]) == {
        "value_left_out": 16,
        "detail_left_out": 4,
    }
    after = (await things_by_name(bob))["Lamp"]
    assert [row["name"] for row in after["applied_classes"]] == [f"Клас {n}" for n in range(16)]
    filled = [
        item
        for block in after["applied_classes"]
        for item in block["fields"]
        if item["value"] is not None
    ]
    assert len(filled) == 128
    # What the form would send back is accepted.
    await bob.ok(
        "PATCH",
        f"/api/things/{after['id']}",
        {"field_values": [{"field_id": item["id"], "value": item["value"]} for item in filled]},
    )


async def test_values_are_read_one_by_one(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    classes = [
        {
            "id": "c1",
            "name": "Значення",
            "fields": [
                {"id": "text", "name": "text", "type": "text"},
                {"id": "blank", "name": "blank", "type": "text"},
                {"id": "later", "name": "later", "type": "text"},
                {"id": "number", "name": "number", "type": "number"},
                {"id": "whole", "name": "whole", "type": "number"},
                {"id": "fraction", "name": "fraction", "type": "number"},
                {"id": "nan", "name": "nan", "type": "number"},
                {"id": "yes", "name": "yes", "type": "number"},
                {"id": "listed", "name": "listed", "type": "number"},
                {"id": "huge", "name": "huge", "type": "number"},
                {"id": "highest", "name": "highest", "type": "number"},
                {"id": "lowest", "name": "lowest", "type": "number"},
                {"id": "slot", "name": "slot", "type": "item"},
            ],
        }
    ]
    thing = {
        "id": "t1",
        "name": "Lamp",
        "classes": ["c1"],
        "values": [
            {"field": "text", "text": "Перше"},
            {"field": "text", "text": "Друге"},
            {"field": "blank", "text": "  "},
            {"field": "later", "text": "  "},
            {"field": "later", "text": "Потім"},
            {"field": "number", "number": "1.5"},
            {"field": "whole", "number": 2},
            {"field": "fraction", "number": 0.25},
            {"field": "nan", "number": "NaN"},
            {"field": "yes", "number": True},
            {"field": "listed", "number": [1]},
            {"field": "huge", "number": "1e18"},
            {"field": "highest", "number": "999999999999999"},
            {"field": "lowest", "number": "-999999999999999"},
            {"field": "slot", "text": "x"},
            {"field": "nope", "text": "x"},
            {"field": ["text"], "text": "x"},
            "not an object",
        ],
    }

    done = await import_own(api_database, bob, own_zip([thing], classes=classes))

    assert warning_counts(done["preview"]["warnings"]) == {"value_left_out": 10}
    after = (await things_by_name(bob))["Lamp"]
    assert {
        item["name"]: item["value"]
        for item in after["applied_classes"][0]["fields"]
        if item["value"] is not None
    } == {
        "text": "Перше",
        "later": "Потім",
        "number": "1.5",
        "whole": "2",
        "fraction": "0.25",
        "highest": "999999999999999",
        "lowest": "-999999999999999",
    }


@pytest.mark.parametrize(
    ("price", "currency", "default", "kept"),
    [
        (None, "UAH", "EUR", (None, "UAH")),
        (None, None, "EUR", (None, None)),
        ("5", "UAH", "EUR", ("5.00", "UAH")),
        (5, "UAH", "EUR", ("5.00", "UAH")),
        (5.5, "UAH", "EUR", ("5.50", "UAH")),
        ("0", "UAH", "EUR", ("0.00", "UAH")),
        ("999999999999.99", "UAH", "EUR", ("999999999999.99", "UAH")),
        ("5", None, "EUR", ("5.00", "EUR")),
    ],
)
async def test_a_price_it_can_use_comes_with_its_currency_or_the_exports(
    api_database, storage, price, currency, default, kept
) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [{"id": "t1", "name": "Lamp", "price": price, "currency": currency}],
        manifest={"default_currency": default},
    )

    done = await import_own(api_database, bob, data)

    assert done["preview"]["warnings"] == []
    after = (await things_by_name(bob))["Lamp"]
    assert (after["price"], after["currency"]) == kept


# "ZZZ" has the shape of a code but is no ISO 4217 currency.
@pytest.mark.parametrize("currency", ["uah", 7, ["UAH"], "ZZZ"])
async def test_a_currency_that_is_none_gives_way_to_the_exports_and_is_counted(
    api_database, storage, currency
) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [{"id": "t1", "name": "Lamp", "price": "5", "currency": currency}],
        manifest={"default_currency": "EUR"},
    )

    done = await import_own(api_database, bob, data)

    assert warning_counts(done["preview"]["warnings"]) == {"detail_left_out": 1}
    assert (await things_by_name(bob))["Lamp"]["currency"] == "EUR"


@pytest.mark.parametrize(
    ("price", "currency", "default"),
    [
        (True, "UAH", "EUR"),
        ([1], "UAH", "EUR"),
        ({"a": 1}, "UAH", "EUR"),
        ("abc", "UAH", "EUR"),
        ("NaN", "UAH", "EUR"),
        ("sNaN", "UAH", "EUR"),
        ("Infinity", "UAH", "EUR"),
        ("-0.01", "UAH", "EUR"),
        ("1000000000000", "UAH", "EUR"),
        ("5", None, None),
        ("5", None, "eur"),
        ("5", None, 7),
        ("5", None, "ZZZ"),
    ],
)
async def test_a_price_it_cannot_use_is_said_and_left_out(
    api_database, storage, price, currency, default
) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [{"id": "t1", "name": "Lamp", "price": price, "currency": currency}],
        manifest={"default_currency": default},
    )

    done = await import_own(api_database, bob, data)

    assert warning_counts(done["preview"]["warnings"]) == {"price_dropped": 1}
    after = (await things_by_name(bob))["Lamp"]
    assert (after["price"], after["currency"]) == (None, None)


def _payload_of(size: int) -> dict:
    """A history entry of exactly ``size`` bytes of UTF-8: an ASCII count would
    say three times that."""

    payload = {f"k{n}": "я" * 10_000 for n in range(3)}
    payload["end"] = ""
    payload["end"] = "x" * (size - len(json.dumps(payload, ensure_ascii=False).encode()))
    return payload


def _dicts(levels: int) -> dict:
    value: dict = {}
    for _ in range(levels):
        value = {"a": value}
    return value


def _lists(levels: int) -> list:
    value: list = []
    for _ in range(levels):
        value = [value]
    return value


async def test_history_is_made_safe_entry_by_entry(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    kept = {
        "text": "a\x00b\ud800",
        "k\x00" + "k" * 300: 1,
        "items": ["x\x00", {"y\x00": "z\x00"}],
        "long": "l" * 20_001,
        "nothing": None,
        "yes": True,
        "half": 1.5,
        "inf": float("inf"),
        "nan": float("nan"),
        "largest": 2**63,
        "smallest": -(2**63),
        "too_large": 2**63 + 1,
        "too_small": -(2**63) - 1,
    }
    events = [
        {"type": "kept", "at": "2020-01-01T00:00:00+00:00", "payload": kept},
        {"type": "t" * 32, "at": "2020-01-02T00:00:00+00:00"},
        {"type": "deep_dicts", "at": "2020-01-03T00:00:00+00:00", "payload": _dicts(16)},
        {"type": "deep_lists", "at": "2020-01-04T00:00:00+00:00", "payload": {"a": _lists(15)}},
        {"type": "large", "at": "2020-01-05T00:00:00+00:00", "payload": _payload_of(64 * 1024)},
        # Left out, each one.
        {"type": "t" * 33, "payload": {}},
        {"type": "Upper", "payload": {}},
        {"type": 5, "payload": {}},
        {"type": ["kept"], "payload": {}},
        {"type": "listed", "payload": ["not an object"]},
        {"type": "too_deep", "payload": _dicts(17)},
        {"type": "too_deep", "payload": {"a": _lists(16)}},
        {"type": "too_large", "payload": _payload_of(64 * 1024 + 1)},
        "not an object",
    ]
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Lamp",
                "created_at": "2019-05-05T10:00:00+00:00",
                "events": [*events, {"type": "undated", "payload": {}}],
            }
        ]
    )

    done = await import_own(api_database, bob, data)

    assert warning_counts(done["preview"]["warnings"]) == {"event_left_out": 8}
    assert done["result"]["history"] == 6
    after = (await things_by_name(bob))["Lamp"]
    rows = {row["event_type"]: row for row in await events_of(bob, after)}
    assert set(rows) == {
        "imported",
        "kept",
        "t" * 32,
        "deep_dicts",
        "deep_lists",
        "large",
        "undated",
    }
    assert rows["kept"]["payload"] == {
        "text": "ab�",
        "k" + "k" * 199: 1,
        "items": ["x", {"y": "z"}],
        "long": "l" * 20_000,
        "nothing": None,
        "yes": True,
        "half": 1.5,
        "inf": None,
        "nan": None,
        "largest": 2**63,
        "smallest": -(2**63),
        "too_large": None,
        "too_small": None,
    }
    assert rows["t" * 32]["payload"] == {}
    assert rows["deep_dicts"]["payload"] == _dicts(16)
    assert rows["deep_lists"]["payload"] == {"a": _lists(15)}
    assert rows["kept"]["created_at"].startswith("2020-01-01")
    # With no date of its own, the Thing's.
    assert rows["undated"]["created_at"].startswith("2019-05-05")


@pytest.mark.parametrize(("raw", "kept"), [(1, True), (True, False), (0, False), ("1", False)])
async def test_an_asset_id_is_a_whole_number_from_one(api_database, storage, raw, kept) -> None:
    bob = await member(api_database, "bob")

    done = await import_own(
        api_database, bob, own_zip([{"id": "t1", "name": "Lamp", "asset_id": raw}])
    )

    assert (await things_by_name(bob))["Lamp"]["asset_id"] == (1 if kept else None)
    assert warning_counts(done["preview"]["warnings"]) == ({} if kept else {"detail_left_out": 1})


async def test_only_a_thing_that_lost_its_number_gets_another(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = [
        {"id": "t1", "name": "First", "asset_id": 7},
        {"id": "t2", "name": "Second", "asset_id": 7},
        {"id": "t3", "name": "None at all"},
    ]

    await import_own(api_database, bob, own_zip(things))

    after = await things_by_name(bob)
    assert after["First"]["asset_id"] == 7
    assert after["Second"]["asset_id"] == 8
    assert after["None at all"]["asset_id"] is None


async def test_details_it_cannot_use_are_counted(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    thing = {
        "id": "t1",
        "name": "Lamp",
        "asset_id": "abc",
        "purchased_at": "garbage",
        "warranty_until": 5,
        "status": "nope",
        "created_at": "x",
        "classes": ["c999"],
        "tags": "notalist",
        "is_place": "yes",
        "details_shown": "no",
        "purchase_shown": 0,
        "model": ["list"],
        "notes": 5,
        "manufacturer": {"a": 1},
        "serial_number": 5,
        "vendor": [1],
        "currency": "nope",
    }

    done = await import_own(api_database, bob, own_zip([thing]))

    assert warning_counts(done["preview"]["warnings"]) == {"detail_left_out": len(thing) - 2}
    assert list(await things_by_name(bob)) == ["Lamp"]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": [1]},
        {"parent": 5},
        {"slot": 5},
        {"tags": [1]},
        {"quantity": "x"},
        {"quantity": True},
        {"quantity": [1]},
        {"photos": "x"},
        {"documents": "x"},
        {"values": "x"},
        {"slot_limits": "x"},
        {"events": "x"},
    ],
    ids=lambda bad: next(iter(bad)),
)
async def test_a_shape_it_cannot_read_is_counted_too(api_database, storage, bad) -> None:
    bob = await member(api_database, "bob")

    status, preview = await upload_own(bob, own_zip([{"id": "t1", "name": "Lamp", **bad}]))

    assert status == 201
    assert warning_counts(preview["preview"]["warnings"])["detail_left_out"] == 1


async def test_a_shape_it_can_use_is_not_counted(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    thing = {
        "id": "t1",
        "name": "Lamp",
        "status": "gone",
        "asset_id": None,
        "notes": "",
        "tags": [],
        "classes": [],
        "is_place": False,
        "details_shown": False,
        "purchase_shown": False,
        "currency": "USD",
        "quantity": 2,
        "photos": [],
        "documents": [],
        "values": [],
        "slot_limits": [],
        "events": [],
    }

    done = await import_own(
        api_database, bob, own_zip([{**thing}, {"id": "t2", "parent": "t1", "name": "In"}])
    )

    assert done["preview"]["warnings"] == []


async def test_a_currency_with_no_price_stays_and_shows_nothing(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    thing = {"id": "t1", "name": "Lamp", "currency": "USD", "purchase_shown": False}

    await import_own(api_database, bob, own_zip([thing]))

    after = (await things_by_name(bob))["Lamp"]
    assert (after["price"], after["currency"]) == (None, "USD")
    assert after["purchase_shown"] is False


async def test_exact_warnings_of_an_archive_with_a_little_of_everything(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    things = [
        {"id": 5, "name": "number id"},
        {"id": "../etc", "name": "path id"},
        {"id": "t1", "name": "One"},
        {"id": "t1", "name": "Same id"},
        {"id": "t2", "parent": "t99", "name": "Orphan"},
        {"id": "t3", "parent": "t4", "name": "Loop a"},
        {"id": "t4", "parent": "t3", "name": "Loop b"},
        {"id": "t5", "name": "Asset", "asset_id": 7},
        {"id": "t6", "name": "Asset again", "asset_id": 7},
        {"id": "t7", "name": "Money", "price": "abc", "quantity": -1},
        {"id": "t8", "name": "x" * 201, "notes": "line\nline"},
        {"id": "t9", "name": "two\nlines"},
        {"id": "t10", "name": "Tags", "tags": [f"tag {n}" for n in range(33)]},
        {
            "id": "t11",
            "name": "Files",
            "photos": [
                {"file": "files/1.png", "name": "ok"},
                {"file": "files/1.png", "name": "again"},
                {"file": "files/9.png", "name": "missing"},
                {"file": ["files/1.png"], "name": "listed"},
            ],
            "documents": [
                {"file": "files/2.pdf", "name": "doc", "kind": "receipt"},
                {"file": "files/3.pdf", "name": "odd", "kind": ["manual"]},
            ],
        },
    ]
    data = own_zip(
        things,
        files={"files/1.png": image_bytes(), "files/2.pdf": PDF, "files/3.pdf": PDF},
        extra_entries={"other/1": b"x", "files/../2": b"x"},
    )

    done = await import_own(api_database, bob, data)

    assert warning_counts(done["preview"]["warnings"]) == {
        "thing_left_out": 3,
        "price_dropped": 1,
        "parent_missing": 1,
        "parent_cycle": 1,
        "asset_id_duplicate": 1,
        "quantity_rounded": 1,
        "text_shortened": 1,
        "text_joined": 1,
        "tags_capped": 1,
        "detail_left_out": 1,
        "attachment_missing": 2,
        "attachment_duplicate": 1,
        "entry_ignored": 2,
    }
    after = await things_by_name(bob)
    documents = (await bob.ok("GET", f"/api/things/{after['Files']['id']}/documents"))["items"]
    assert sorted((row["name"], row["kind"]) for row in documents) == [
        ("doc", "receipt"),
        ("odd", "other"),
    ]


async def test_a_class_of_a_name_here_gets_the_fields_it_lacks(api_database, storage) -> None:
    """``Server`` is Bob's class, which lacks both fields: they are added to it.
    The export's ``Server (2)`` is a class of its own, under its own name."""

    bob = await member(api_database, "bob")
    mine = await bob.ok("POST", "/api/classes", {"name": "Server", "fields": []})

    def fields(prefix: str) -> list[dict]:
        return [
            {"id": f"{prefix}1", "name": "Host", "type": "text", "required": True},
            {"id": f"{prefix}2", "name": "Bays", "type": "item"},
        ]

    classes = [
        {"id": "c1", "name": "Server", "fields": fields("a")},
        {"id": "c2", "name": "Server (2)", "fields": fields("b")},
    ]
    things = [
        {
            "id": "t1",
            "name": "Both",
            "classes": ["c1", "c2"],
            "values": [{"field": "a1", "text": "first"}, {"field": "b1", "text": "second"}],
            "slot_limits": [
                {"field": "a2", "min": 1, "max": 2},
                {"field": "b2", "min": 3, "max": 4},
            ],
        }
    ]

    status, preview = await upload_own(bob, own_zip(things, classes=classes))
    assert status == 201
    assert preview["preview"]["classes"] == [
        {"exported_name": "Server", "name": "Server", "matched": True},
        {"exported_name": "Server (2)", "name": "Server (2)", "matched": False},
    ]
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")

    assert done["status"] == "done", done
    assert (done["result"]["classes_created"], done["result"]["classes_matched"]) == (1, 1)
    assert done["result"]["warnings"] == []
    after = (await things_by_name(bob))["Both"]
    assert [row["name"] for row in after["applied_classes"]] == ["Server", "Server (2)"]
    assert after["applied_classes"][0]["id"] == mine["id"]
    named = {item["name"]: item for item in after["applied_classes"][0]["fields"]}
    # Required, it would mark every Server of Bob's that has none.
    assert named["Host"]["value"] == "first" and named["Host"]["required"] is False
    assert (named["Bays"]["slot"]["min"], named["Bays"]["slot"]["max"]) == (1, 2)
    other = {item["name"]: item for item in after["applied_classes"][1]["fields"]}
    assert other["Host"]["value"] == "second" and other["Host"]["required"] is True


async def test_a_name_the_search_reads_as_another_goes_on_counting(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    other = {"name": "Node js box", "fields": [{"name": "Other", "type": "text"}]}
    await bob.ok("POST", "/api/classes", other)
    await bob.ok("POST", "/api/classes", {**other, "name": "Node js box (2)"})
    await bob.ok("POST", "/api/classes", {**other, "name": "д" * 60 + " " + "д" * 59})
    long = "д" * 60 + "." + "д" * 59
    classes = [
        {
            "id": "c1",
            "name": "Node.js box",
            "fields": [{"id": "f1", "name": "Mine", "type": "text"}],
        },
        {"id": "c2", "name": long, "fields": [{"id": "f2", "name": "Mine", "type": "text"}]},
    ]

    done = await import_own(api_database, bob, own_zip([], classes=classes))

    assert [row["name"] for row in done["preview"]["classes"]] == [
        "Node.js box (3)",
        long[:116] + " (2)",
    ]
    names = {row["name"] for row in (await bob.ok("GET", "/api/classes"))["items"]}
    assert {"Node.js box (3)", long[:116] + " (2)"} <= names


async def test_a_custom_field_goes_to_its_block_and_hidden_fields_to_theirs(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    builtin = {
        "purchase": {
            "hidden_fields": ["vendor", "price", "nope", 5, ["model"]],
            "fields": [
                {"id": "p2", "name": "Друге", "type": "text"},
                {"id": "p1", "name": "Перше", "type": "number", "unit": "шт"},
            ],
        },
        "details": {"hidden_fields": ["model", "vendor"], "fields": []},
    }
    thing = {
        "id": "t1",
        "name": "Lamp",
        "values": [{"field": "p1", "number": 3}, {"field": "p2", "text": "x"}],
    }

    await import_own(api_database, bob, own_zip([thing], builtin=builtin))

    after = (await things_by_name(bob))["Lamp"]
    assert [item["name"] for item in after["builtin_fields"]["purchase"]] == ["Друге", "Перше"]
    assert after["builtin_fields"]["details"] == []
    named = {item["name"]: item for item in after["builtin_fields"]["purchase"]}
    assert named["Перше"]["value"] == "3" and named["Перше"]["unit"] == "шт"
    assert named["Друге"]["value"] == "x"
    # Price cannot be hidden; a block's columns are its own.
    assert sorted(after["hidden_fields"]) == ["model", "vendor"]
    assert await _positions(api_database, "Друге") == [0, 1]


async def _positions(api_database, field_name: str) -> list[int]:
    """Where the fields of the block holding ``field_name`` stand: moving one needs them apart."""

    async with api_database.session_factory() as db:
        class_id = await db.scalar(select(ClassField.class_id).where(ClassField.name == field_name))
        rows = await db.execute(
            select(ClassField.position)
            .where(ClassField.class_id == class_id)
            .order_by(ClassField.position)
        )
        return list(rows.scalars())


async def test_an_empty_section_changes_nothing_so_the_next_import_still_can(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")

    await import_own(api_database, bob, own_zip([], builtin={"details": {}}))
    await import_own(
        api_database, bob, own_zip([], builtin={"details": {"hidden_fields": ["model"]}})
    )

    block = await bob.ok("GET", "/api/classes/builtin")
    details = next(item for item in block["items"] if item["key"] == "details")
    assert [item["name"] for item in details["fields"] if item["hidden"]] == ["Model"]


async def test_an_empty_workspace_takes_all_of_an_exports_built_in_fields(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    builtin = {
        "details": {
            "hidden_fields": ["model"],
            "fields": [{"id": "b1", "name": "Вага", "type": "number"}],
        },
        "purchase": {"hidden_fields": ["vendor"]},
    }

    status, preview = await upload_own(
        bob, own_zip([{"id": "t1", "name": "Lamp"}], builtin=builtin)
    )

    assert status == 201
    assert preview["preview"]["builtin"] == [
        {"block": "Details", "fields": ["Вага"], "hidden": ["Model"]},
        {"block": "Purchase & warranty", "fields": [], "hidden": ["Shop"]},
    ]
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    after = (await things_by_name(bob))["Lamp"]
    assert [item["name"] for item in after["builtin_fields"]["details"]] == ["Вага"]
    assert sorted(after["hidden_fields"]) == ["model", "vendor"]


async def test_a_part_of_a_workspace_leaves_this_ones_built_in_fields_alone(
    api_database, storage
) -> None:
    """A screw from someone who hides Model: Bob's own Thing must not lose its model,
    nor his block gain fields no imported Thing fills."""

    bob = await member(api_database, "bob")
    await bob.thing("Mine", model="X-100")
    builtin = {
        "details": {
            "hidden_fields": ["model"],
            "fields": [
                {"id": "b1", "name": "Прошивка", "type": "text"},
                {"id": "b2", "name": "Вага", "type": "number", "unit": "kg"},
            ],
        }
    }
    screw = {"id": "t1", "name": "Screw", "values": [{"field": "b2", "number": 2}]}

    status, preview = await upload_own(bob, own_zip([screw], builtin=builtin))

    assert status == 201
    assert preview["preview"]["builtin"] == [{"block": "Details", "fields": ["Вага"], "hidden": []}]
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["result"]["warnings"] == []
    after = await things_by_name(bob)
    assert after["Mine"]["hidden_fields"] == [] and after["Mine"]["model"] == "X-100"
    assert [item["name"] for item in after["Screw"]["builtin_fields"]["details"]] == ["Вага"]
    assert after["Screw"]["builtin_fields"]["details"][0]["value"] == "2"


async def test_a_block_this_workspace_changed_keeps_its_hidden_fields_even_with_no_things(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    await bob.edit_class_ok(
        "/api/classes/builtin/details", {"hidden_fields": ["serial_number"], "fields": []}
    )
    builtin = {"details": {"hidden_fields": ["model"]}}

    status, preview = await upload_own(bob, own_zip([], builtin=builtin))

    assert status == 201
    assert preview["preview"]["builtin"] == []


async def test_a_required_built_in_field_does_not_mark_the_things_already_here(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    await bob.thing("Mine")
    builtin = {
        "details": {"fields": [{"id": "b1", "name": "Прошивка", "type": "text", "required": True}]}
    }
    screw = {"id": "t1", "name": "Screw", "values": [{"field": "b1", "text": "2.10"}]}

    await import_own(api_database, bob, own_zip([screw], builtin=builtin))

    assert (await bob.ok("GET", "/api/dashboard"))["needs_attention_count"] == 0
    after = await things_by_name(bob)
    assert after["Mine"]["missing_required"] == []
    assert after["Screw"]["builtin_fields"]["details"][0]["required"] is False


async def test_an_empty_workspace_takes_a_built_in_field_as_required(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    builtin = {
        "details": {
            "fields": [
                {"id": "b1", "name": "Прошивка", "type": "text", "required": True},
                {"id": "b2", "name": "Колір", "type": "text"},
            ]
        }
    }

    await import_own(api_database, bob, own_zip([{"id": "t1", "name": "Screw"}], builtin=builtin))

    after = (await things_by_name(bob))["Screw"]
    assert after["builtin_fields"]["details"][0]["required"] is True
    assert after["missing_required"] == ["Прошивка"]


async def test_a_part_with_no_values_changes_nothing_and_says_nothing(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    await bob.thing("Mine")
    builtin = {
        "details": {
            "hidden_fields": ["model"],
            "fields": [{"id": "b1", "name": "Прошивка", "type": "text"}],
        }
    }

    status, preview = await upload_own(
        bob, own_zip([{"id": "t1", "name": "Screw"}], builtin=builtin)
    )

    assert status == 201
    assert preview["preview"]["builtin"] == []
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    blocks = (await bob.ok("GET", "/api/classes/builtin"))["items"]
    details = next(item for item in blocks if item["key"] == "details")
    assert details["custom_fields"] == []
    assert not [item for item in details["fields"] if item["hidden"]]


@pytest.mark.parametrize(
    ("mine", "theirs", "same"),
    [
        ("GB", "GB", True),
        ("GB", " GB ", True),
        ("GB", "gb", False),
        ("MW", "mW", False),
        ("GB", "MB", False),
        ("GB", None, False),
        (None, "GB", False),
    ],
)
async def test_another_unit_is_another_class_and_another_built_in_field(
    api_database, storage, mine, theirs, same
) -> None:
    bob = await member(api_database, "bob")
    await bob.ok(
        "POST",
        "/api/classes",
        {"name": "RAM", "fields": [{"name": "Size", "type": "number", "unit": mine}]},
    )
    await bob.edit_class_ok(
        "/api/classes/builtin/details",
        {"hidden_fields": [], "fields": [{"name": "Weight", "type": "number", "unit": mine}]},
    )
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Stick",
                "classes": ["c1"],
                "values": [{"field": "f1", "number": 32}, {"field": "b1", "number": 16}],
            }
        ],
        classes=[
            {
                "id": "c1",
                "name": "RAM",
                "fields": [{"id": "f1", "name": "Size", "type": "number", "unit": theirs}],
            }
        ],
        builtin={
            "details": {
                "fields": [{"id": "b1", "name": "Weight", "type": "number", "unit": theirs}]
            }
        },
    )

    status, preview = await upload_own(bob, data)

    assert status == 201
    # Bob's RAM either way; a Size in another unit cannot be added to it.
    assert preview["preview"]["classes"] == [
        {"exported_name": "RAM", "name": "RAM", "matched": True}
    ]
    assert [row["can_add"] for row in preview["preview"]["additions"] if not row["builtin"]] == (
        [] if same else [False]
    )
    assert preview["preview"]["builtin"] == (
        [] if same else [{"block": "Details", "fields": ["Weight (2)"], "hidden": []}]
    )
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    after = (await things_by_name(bob))["Stick"]
    assert [row["name"] for row in after["applied_classes"]] == (
        ["RAM"] if same else ["RAM", "Imported extras"]
    )
    size = after["applied_classes"][0 if same else 1]["fields"][0]
    assert size["name"] == ("Size" if same else "RAM · Size")
    assert size["value"] == "32" and size["unit"] == (mine if same else theirs)
    weight_unit = mine if same else theirs
    named = {item["name"]: item for item in after["builtin_fields"]["details"]}
    weight = named["Weight" if same else "Weight (2)"]
    assert weight["value"] == "16" and weight["unit"] == weight_unit


async def test_built_in_fields_are_found_or_get_a_name_of_their_own(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    mine = await bob.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": [],
            "fields": [{"name": "Вага", "type": "text"}, {"name": "Колір", "type": "text"}],
        },
    )
    builtin = {
        "details": {
            "fields": [
                # Of this name and type: that field.
                {"id": "same", "name": "КОЛІР", "type": "text"},
                # Taken with another type: the next name, which the export's next one wants.
                {"id": "other", "name": "Вага", "type": "number"},
                {"id": "next", "name": "Вага (2)", "type": "text"},
                # The Thing's own column.
                {"id": "own", "name": "quantity", "type": "text"},
            ]
        },
        "purchase": {"fields": [{"id": "cur", "name": "Currency", "type": "text"}]},
    }
    thing = {
        "id": "t1",
        "name": "Lamp",
        "values": [
            {"field": "same", "text": "синій"},
            {"field": "other", "number": 3},
            {"field": "next", "text": "важка"},
            {"field": "own", "text": "багато"},
            {"field": "cur", "text": "гривня"},
        ],
    }

    done = await import_own(api_database, bob, own_zip([thing], builtin=builtin))

    assert done["result"]["warnings"] == []
    after = (await things_by_name(bob))["Lamp"]
    details = {item["name"]: item for item in after["builtin_fields"]["details"]}
    assert details["Колір"]["id"] == mine["custom_fields"][1]["id"]
    assert details["Колір"]["value"] == "синій"
    assert details["Вага (2)"]["value"] == "3" and details["Вага (2)"]["type"] == "number"
    assert details["Вага (2) (2)"]["value"] == "важка"
    assert details["quantity (2)"]["value"] == "багато"
    assert sorted(details) == ["quantity (2)", "Вага", "Вага (2)", "Вага (2) (2)", "Колір"]
    # What it adds goes after what is there.
    assert await _positions(api_database, "Колір") == [0, 1, 2, 3, 4]
    purchase = {item["name"]: item for item in after["builtin_fields"]["purchase"]}
    assert purchase["Currency (2)"]["value"] == "гривня"


async def test_a_block_with_no_room_left_loses_the_value_and_says_so(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    await bob.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": [],
            "fields": [{"name": f"Поле {n}", "type": "text"} for n in range(64)],
        },
    )
    builtin = {
        "details": {
            "fields": [
                {"id": "b1", "name": "Нове", "type": "text"},
                # It is there already: no room needed.
                {"id": "b2", "name": "Поле 0", "type": "text"},
            ]
        }
    }
    thing = {
        "id": "t1",
        "name": "Lamp",
        "values": [{"field": "b1", "text": "x"}, {"field": "b2", "text": "y"}],
    }

    done = await import_own(api_database, bob, own_zip([thing], builtin=builtin))

    # No room in the block: the new one is kept apart in Imported extras.
    assert done["result"]["warnings"] == []
    assert [row["can_add"] for row in done["preview"]["additions"]] == [False]
    after = (await things_by_name(bob))["Lamp"]
    assert len(after["builtin_fields"]["details"]) == 64
    assert after["builtin_fields"]["details"][0]["value"] == "y"
    (extras,) = after["applied_classes"]
    assert [(item["name"], item["value"]) for item in extras["fields"]] == [("Details · Нове", "x")]

    # Skipped, it is left out, without a word.
    bob = await member(api_database, "carol")
    await bob.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": [],
            "fields": [{"name": f"Поле {n}", "type": "text"} for n in range(64)],
        },
    )
    done = await import_own(
        api_database, bob, own_zip([thing], builtin=builtin), choices={"fields": {"b1": "skip"}}
    )
    assert done["result"]["warnings"] == []
    assert (await things_by_name(bob))["Lamp"]["applied_classes"] == []


async def test_a_block_with_room_for_one_more_takes_it(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    await bob.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": [],
            "fields": [{"name": f"Поле {n}", "type": "text"} for n in range(63)],
        },
    )
    builtin = {
        "details": {
            "fields": [
                {"id": "b1", "name": "Нове", "type": "text"},
                {"id": "b2", "name": "Зайве", "type": "text"},
            ]
        }
    }
    thing = {
        "id": "t1",
        "name": "Lamp",
        "values": [{"field": "b1", "text": "x"}, {"field": "b2", "text": "y"}],
    }

    done = await import_own(api_database, bob, own_zip([thing], builtin=builtin))

    assert [(row["field_name"], row["why"]) for row in done["preview"]["additions"]] == [
        ("Нове", None),
        ("Зайве", "full"),
    ]
    lamp = (await things_by_name(bob))["Lamp"]
    details = lamp["builtin_fields"]["details"]
    assert len(details) == 64
    assert {item["name"]: item["value"] for item in details}["Нове"] == "x"
    assert lamp["applied_classes"][0]["fields"][0]["value"] == "y"


@pytest.mark.parametrize(
    ("block", "flag"), [("details", "details_shown"), ("purchase", "purchase_shown")]
)
async def test_a_value_of_a_block_the_thing_does_not_show_stays_out(
    api_database, storage, block, flag
) -> None:
    bob = await member(api_database, "bob")
    builtin = {block: {"fields": [{"id": "b1", "name": "Своє", "type": "text"}]}}
    value = [{"field": "b1", "text": "x"}]
    things = [
        {"id": "t1", "name": "Shows it", "values": value},
        {"id": "t2", "name": "Hides it", flag: False, "values": value},
    ]

    done = await import_own(api_database, bob, own_zip(things, builtin=builtin))

    assert [item["message"] for item in done["result"]["warnings"]] == [
        "Hides it: 1 of its values left out"
    ]
    after = await things_by_name(bob)
    assert after["Shows it"]["builtin_fields"][block][0]["value"] == "x"
    assert after["Hides it"][flag] is False


async def test_a_value_of_a_class_the_thing_does_not_carry_stays_out(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    classes = [{"id": "c1", "name": "Клас", "fields": [{"id": "f1", "name": "F", "type": "text"}]}]
    thing = {"id": "t1", "name": "Lamp", "values": [{"field": "f1", "text": "x"}]}

    done = await import_own(api_database, bob, own_zip([thing], classes=classes))

    assert [item["message"] for item in done["result"]["warnings"]] == [
        "Lamp: 1 of its values left out"
    ]
    assert (await things_by_name(bob))["Lamp"]["applied_classes"] == []
