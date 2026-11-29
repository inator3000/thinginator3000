"""Date, Choice and Yes/No class fields: what each keeps, what it refuses,
how a field changes to and from them, and how the search reads them."""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, things_by_name
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

ROUTE_BULK = "/api/things:bulk-edit"


async def _lens_class(alice: Member, **extra) -> dict:
    return await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "fields": [
                {"name": "Serviced", "type": "date", "required": True},
                {"name": "Mount", "type": "choice", "options": ["EF", "RF", "E"]},
                {"name": "Stabilised", "type": "boolean", "required": True},
                {"name": "Notes", "type": "text"},
            ],
            **extra,
        },
    )


def _ids(cls: dict) -> dict[str, str]:
    return {item["name"]: item["id"] for item in cls["fields"]}


def _value(thing: dict, name: str) -> str | None:
    for applied in thing["applied_classes"]:
        for item in applied["fields"]:
            if item["name"] == name:
                return item["value"]
    raise AssertionError(name)


async def _put(alice: Member, thing: dict, field_id: str, value: str | None):
    return await alice.call(
        "PUT",
        f"/api/things/{thing['id']}/fields",
        {"values": [{"field_id": field_id, "value": value}]},
    )


async def test_a_class_saves_the_three_types_with_the_choices_in_order(api_database) -> None:
    alice = await member(api_database, "types-save")
    cls = await _lens_class(alice)
    fields = {item["name"]: item for item in cls["fields"]}
    assert fields["Serviced"]["type"] == "date"
    assert fields["Mount"]["type"] == "choice"
    assert fields["Mount"]["options"] == ["EF", "RF", "E"]
    assert fields["Stabilised"]["type"] == "boolean"
    assert fields["Notes"]["options"] == []
    # Read back as saved.
    again = await alice.ok("GET", f"/api/classes/{cls['id']}")
    assert {item["name"]: item["options"] for item in again["fields"]}["Mount"] == ["EF", "RF", "E"]


@pytest.mark.parametrize(
    "field",
    [
        # A choice needs a list, and only a choice has one.
        {"name": "Mount", "type": "choice"},
        {"name": "Mount", "type": "choice", "options": []},
        {"name": "Mount", "type": "text", "options": ["EF"]},
        {"name": "Mount", "type": "date", "options": ["EF"]},
        # Each option once (in any case), not blank, one line, short.
        {"name": "Mount", "type": "choice", "options": ["EF", "ef"]},
        {"name": "Mount", "type": "choice", "options": ["EF", "  "]},
        {"name": "Mount", "type": "choice", "options": ["E\nF"]},
        {"name": "Mount", "type": "choice", "options": ["x" * 65]},
        {"name": "Mount", "type": "choice", "options": [f"o{n}" for n in range(101)]},
        # Units are for numbers.
        {"name": "Serviced", "type": "date", "unit": "d"},
        {"name": "Stabilised", "type": "boolean", "unit": "x"},
    ],
)
async def test_a_field_whose_settings_do_not_fit_its_type_is_refused(api_database, field) -> None:
    alice = await member(api_database, "types-refused")
    status, _body, _ = await alice.call("POST", "/api/classes", {"name": "Lens", "fields": [field]})
    assert status == 422, field


async def test_options_are_trimmed_and_100_of_64_characters_fit(api_database) -> None:
    alice = await member(api_database, "types-trim")
    many = [f"{n:03d}" + "x" * 61 for n in range(100)]
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "fields": [
                {"name": "Mount", "type": "choice", "options": ["  EF ", "RF"]},
                {"name": "Many", "type": "choice", "options": many},
            ],
        },
    )
    assert cls["fields"][0]["options"] == ["EF", "RF"]
    assert cls["fields"][1]["options"] == many


async def test_each_type_keeps_only_values_of_its_kind(api_database) -> None:
    alice = await member(api_database, "types-values")
    cls = await _lens_class(alice)
    ids = _ids(cls)
    lens = await alice.thing("Lens", class_ids=[cls["id"]])
    # Required and empty: needs attention; for Yes/No until it is answered.
    assert lens["missing_required"] == ["Serviced", "Stabilised"]

    refused = [
        ("Serviced", "29.11.2026"),
        ("Serviced", "2026-11-31"),
        ("Serviced", "2026-11-29T10:00"),
        ("Serviced", "tomorrow"),
        ("Mount", "Z"),
        ("Stabilised", "maybe"),
        ("Stabilised", "1"),
    ]
    for name, bad in refused:
        status, body, _ = await _put(alice, lens, ids[name], bad)
        assert status == 422, (name, bad)
        assert body["detail"]["code"] == "thing.invalid_field_value", (name, bad)
        assert body["detail"]["params"]["field_id"] == ids[name]

    saved = await alice.ok(
        "PUT",
        f"/api/things/{lens['id']}/fields",
        {
            "values": [
                {"field_id": ids["Serviced"], "value": " 2026-11-29 "},
                # An option in another case is that option.
                {"field_id": ids["Mount"], "value": "rf"},
                {"field_id": ids["Stabilised"], "value": "No"},
            ]
        },
    )
    assert _value(saved, "Serviced") == "2026-11-29"
    assert _value(saved, "Mount") == "RF"
    # "No" is an answer: the Thing no longer needs attention for it.
    assert _value(saved, "Stabilised") == "false"
    assert saved["missing_required"] == []
    yes = await alice.ok(
        "PUT",
        f"/api/things/{lens['id']}/fields",
        {"values": [{"field_id": ids["Stabilised"], "value": "true"}]},
    )
    # History says each change with its field's type: a page reads true as Yes.
    events = (await alice.ok("GET", f"/api/things/{lens['id']}/events", limit=1))["items"]
    (change,) = events[0]["payload"]["changes"]
    assert (change["type"], change["from"], change["to"]) == ("boolean", "false", "true")
    assert _value(yes, "Stabilised") == "true"
    # The Thing's page knows the list a choice takes.
    mount = next(f for f in yes["applied_classes"][0]["fields"] if f["name"] == "Mount")
    assert mount["options"] == ["EF", "RF", "E"]
    cleared = await alice.ok(
        "PUT",
        f"/api/things/{lens['id']}/fields",
        {"values": [{"field_id": ids["Stabilised"], "value": None}]},
    )
    assert _value(cleared, "Stabilised") is None
    assert cleared["missing_required"] == ["Stabilised"]


async def test_a_default_must_be_a_value_of_the_type(api_database) -> None:
    alice = await member(api_database, "types-default")
    for field, default in [
        ({"name": "Serviced", "type": "date"}, "soon"),
        ({"name": "Mount", "type": "choice", "options": ["EF"]}, "RF"),
        ({"name": "Stabilised", "type": "boolean"}, "perhaps"),
    ]:
        status, body, _ = await alice.call(
            "POST", "/api/classes", {"name": "Lens", "fields": [{**field, "default": default}]}
        )
        assert status == 422, field
        assert body["detail"]["code"] == "class.field_default_invalid", field

    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "fields": [
                {"name": "Serviced", "type": "date", "default": "2026-01-02"},
                {"name": "Mount", "type": "choice", "options": ["EF", "RF"], "default": "rf"},
                {"name": "Stabilised", "type": "boolean", "default": "yes"},
            ],
        },
    )
    assert [item["default"] for item in cls["fields"]] == ["2026-01-02", "RF", "true"]
    lens = await alice.thing("Lens", class_ids=[cls["id"]])
    assert [_value(lens, n) for n in ("Serviced", "Mount", "Stabilised")] == [
        "2026-01-02",
        "RF",
        "true",
    ]


async def _edit_fields(alice: Member, cls: dict, fields: list[dict]):
    return await alice.edit_class(
        f"/api/classes/{cls['id']}", {"name": cls["name"], "fields": fields}
    )


def _spec(item: dict, **changes) -> dict:
    spec = {"id": item["id"], "name": item["name"], "type": item["type"], **changes}
    if spec["type"] == "choice" and "options" not in changes:
        spec["options"] = item["options"]
    return spec


async def test_a_text_field_becomes_a_date_when_every_value_is_one(api_database) -> None:
    alice = await member(api_database, "types-retype")
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "Box", "fields": [{"name": "When", "type": "text"}]}
    )
    (when,) = cls["fields"]
    a = await alice.thing("A", class_ids=[cls["id"]])
    b = await alice.thing("B", class_ids=[cls["id"]])
    await alice.ok(
        "PUT",
        f"/api/things/{a['id']}/fields",
        {"values": [{"field_id": when["id"], "value": "2026-11-29"}]},
    )
    await alice.ok(
        "PUT",
        f"/api/things/{b['id']}/fields",
        {"values": [{"field_id": when["id"], "value": "last spring"}]},
    )

    # One value is no date: refused, saying how many do not fit.
    status, body, _ = await _edit_fields(alice, cls, [_spec(when, type="date")])
    assert status == 409
    assert body["detail"]["code"] == "class.field_type_in_use"
    assert body["detail"]["params"]["values_count"] == 2
    assert body["detail"]["params"]["unconverted_count"] == 1
    assert "1 of 2" in body["detail"]["message"]

    await alice.ok(
        "PUT",
        f"/api/things/{b['id']}/fields",
        {"values": [{"field_id": when["id"], "value": "2025-03-01"}]},
    )
    saved = await alice.edit_class_ok(
        f"/api/classes/{cls['id']}", {"name": "Box", "fields": [_spec(when, type="date")]}
    )
    assert saved["fields"][0]["type"] == "date"
    assert _value(await alice.ok("GET", f"/api/things/{a['id']}"), "When") == "2026-11-29"

    # Back to text, and on to a choice whose list holds every value.
    saved = await alice.edit_class_ok(
        f"/api/classes/{cls['id']}", {"name": "Box", "fields": [_spec(when, type="text")]}
    )
    status, body, _ = await _edit_fields(
        alice, saved, [_spec(when, type="choice", options=["2026-11-29"])]
    )
    assert status == 409 and body["detail"]["params"]["unconverted_count"] == 1
    saved = await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {
            "name": "Box",
            "fields": [_spec(when, type="choice", options=["2025-03-01", "2026-11-29"])],
        },
    )
    assert saved["fields"][0]["type"] == "choice"


async def test_a_yes_no_field_becomes_text_as_yes_and_no(api_database) -> None:
    alice = await member(api_database, "types-bool-text")
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "Box", "fields": [{"name": "Sealed", "type": "boolean"}]}
    )
    (sealed,) = cls["fields"]
    a = await alice.thing("A", class_ids=[cls["id"]])
    await alice.ok(
        "PUT",
        f"/api/things/{a['id']}/fields",
        {"values": [{"field_id": sealed["id"], "value": "yes"}]},
    )
    saved = await alice.edit_class_ok(
        f"/api/classes/{cls['id']}", {"name": "Box", "fields": [_spec(sealed, type="text")]}
    )
    assert saved["fields"][0]["type"] == "text"
    assert _value(await alice.ok("GET", f"/api/things/{a['id']}"), "Sealed") == "Yes"
    # And back: Yes reads as yes.
    await alice.edit_class_ok(
        f"/api/classes/{cls['id']}", {"name": "Box", "fields": [_spec(sealed, type="boolean")]}
    )
    assert _value(await alice.ok("GET", f"/api/things/{a['id']}"), "Sealed") == "true"


async def test_an_option_in_use_stays_unless_renamed(api_database) -> None:
    alice = await member(api_database, "types-options")
    cls = await _lens_class(alice)
    mount = next(item for item in cls["fields"] if item["name"] == "Mount")
    lens = await alice.thing("Lens", class_ids=[cls["id"]])
    await alice.ok(
        "PUT",
        f"/api/things/{lens['id']}/fields",
        {"values": [{"field_id": mount["id"], "value": "RF"}]},
    )
    others = [_spec(item) for item in cls["fields"] if item["name"] != "Mount"]

    status, body, _ = await _edit_fields(alice, cls, [*others, _spec(mount, options=["EF", "E"])])
    assert status == 409
    assert body["detail"]["code"] == "class.option_in_use"
    assert body["detail"]["params"] == {"field": "Mount", "option": "RF", "values_count": 1}

    # Unused options go, new ones come, the order changes freely.
    saved = await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {"name": "Lens", "fields": [*others, _spec(mount, options=["Z", "RF"])]},
    )
    assert next(f for f in saved["fields"] if f["name"] == "Mount")["options"] == ["Z", "RF"]

    # A rename carries the values along, and a default that was the old name.
    saved = await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {
            "name": "Lens",
            "fields": [
                *others,
                _spec(
                    mount,
                    options=["Z", "RF mount"],
                    option_renames={"RF": "RF mount"},
                    default="RF",
                ),
            ],
        },
    )
    assert _value(await alice.ok("GET", f"/api/things/{lens['id']}"), "Mount") == "RF mount"
    assert next(f for f in saved["fields"] if f["name"] == "Mount")["default"] == "RF mount"


async def test_the_search_filters_and_sorts_by_the_three_types(api_database) -> None:
    alice = await member(api_database, "types-search")
    cls = await _lens_class(alice)
    ids = _ids(cls)
    for name, serviced, mount, stabilised in [
        ("Old", "2024-05-01", "EF", "false"),
        ("Mid", "2025-06-14", "E", "true"),
        ("New", "2026-11-29", "RF", None),
    ]:
        values = [
            {"field_id": ids["Serviced"], "value": serviced},
            {"field_id": ids["Mount"], "value": mount},
        ]
        if stabilised is not None:
            values.append({"field_id": ids["Stabilised"], "value": stabilised})
        await alice.thing(name, class_ids=[cls["id"]], field_values=values)

    async def names(q: str) -> list[str]:
        out = await alice.ok("GET", "/api/things", q=q)
        return [item["name"] for item in out["items"]]

    async def found(q: str) -> set[str]:
        return set(await names(q))

    assert await found("lens.serviced>2025-01-01") == {"Mid", "New"}
    assert await found("lens.serviced>=2025-06-14") == {"Mid", "New"}
    assert await found("lens.serviced<2025") == {"Old"}
    assert await found("lens.serviced:2025") == {"Mid"}
    assert await found("lens.serviced:2025-06") == {"Mid"}
    assert await found("lens.serviced=2026-11-29") == {"New"}
    assert await found("lens.serviced:2024..2025") == {"Old", "Mid"}
    assert await found("lens.mount:rf") == {"New"}
    assert await found("lens.mount=E") == {"Mid"}
    assert await found("lens.mount!=E") == {"Old", "New"}
    assert await found("lens.stabilised:yes") == {"Mid"}
    assert await found("lens.stabilised:no") == {"Old"}
    assert await found("!lens.stabilised") == {"New"}
    # A plain word is no yes/no answer.
    assert await found("true") == set()

    for q, message in [
        ("lens.serviced>soon", "date"),
        ("lens.mount:Z", "EF, RF, E"),
        ("lens.stabilised:maybe", "yes or no"),
        ("lens.stabilised>yes", "yes or no"),
    ]:
        status, body, _ = await alice.call("GET", "/api/things", q=q)
        assert status == 422, q
        assert message in str(body["detail"]), (q, body)

    assert await names("sort:lens.serviced") == ["Old", "Mid", "New"]
    assert await names("sort:lens.serviced:desc") == ["New", "Mid", "Old"]
    # A choice sorts in the order of its list; No before Yes, unanswered last.
    assert await names("sort:lens.mount") == ["Old", "New", "Mid"]
    assert await names("sort:lens.stabilised") == ["Old", "Mid", "New"]


async def test_a_bulk_edit_takes_the_types_as_a_single_edit_does(api_database) -> None:
    alice = await member(api_database, "types-bulk")
    cls = await _lens_class(alice)
    ids = _ids(cls)
    a = await alice.thing("A", class_ids=[cls["id"]])
    b = await alice.thing("B", class_ids=[cls["id"]])
    status, body, _ = await alice.call(
        "POST",
        ROUTE_BULK,
        {
            "ids": [a["id"], b["id"]],
            "edit": {"field_values": [{"field_id": ids["Mount"], "value": "Z"}]},
        },
    )
    assert status == 422
    assert body["detail"]["code"] == "thing.invalid_field_value"
    await alice.ok(
        "POST",
        ROUTE_BULK,
        {
            "ids": [a["id"], b["id"]],
            "edit": {
                "field_values": [
                    {"field_id": ids["Mount"], "value": "ef"},
                    {"field_id": ids["Stabilised"], "value": "no"},
                    {"field_id": ids["Serviced"], "value": "2026-02-03"},
                ]
            },
        },
    )
    for thing in (a, b):
        got = await alice.ok("GET", f"/api/things/{thing['id']}")
        assert [_value(got, n) for n in ("Mount", "Stabilised", "Serviced")] == [
            "EF",
            "false",
            "2026-02-03",
        ]


async def test_a_date_field_follows_bought_on_and_a_choice_follows_nothing(api_database) -> None:
    alice = await member(api_database, "types-follow")
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "fields": [{"name": "Got", "type": "date", "follows": {"column": "purchased_at"}}],
        },
    )
    lens = await alice.thing("Lens", class_ids=[cls["id"]], purchased_at="2026-03-04")
    assert _value(await alice.ok("GET", f"/api/things/{lens['id']}"), "Got") == "2026-03-04"
    # Only a date follows a date.
    status, _body, _ = await alice.call(
        "POST",
        "/api/classes",
        {
            "name": "Cap",
            "fields": [{"name": "Got", "type": "text", "follows": {"column": "purchased_at"}}],
        },
    )
    assert status == 422
    other = await _lens_class(alice, name="Body")
    mount = next(item for item in other["fields"] if item["name"] == "Mount")
    status, body, _ = await alice.call(
        "POST",
        "/api/classes",
        {
            "name": "Cap",
            "fields": [
                {
                    "name": "Mount",
                    "type": "choice",
                    "options": ["EF"],
                    "follows": {"field_id": mount["id"]},
                }
            ],
        },
    )
    assert status == 422
    assert body["detail"]["code"] == "class.field_source_invalid"


async def test_values_a_save_carries_over_are_in_each_things_history(api_database) -> None:
    alice = await member(api_database, "types-history")
    cls = await _lens_class(alice)
    mount = next(item for item in cls["fields"] if item["name"] == "Mount")
    lens = await alice.thing("Lens", class_ids=[cls["id"]])
    await alice.ok(
        "PUT",
        f"/api/things/{lens['id']}/fields",
        {"values": [{"field_id": mount["id"], "value": "EF"}]},
    )
    before = await alice.ok("GET", f"/api/things/{lens['id']}")
    others = [_spec(item) for item in cls["fields"] if item["name"] != "Mount"]
    await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {
            "name": "Lens",
            "fields": [
                *others,
                _spec(mount, options=["Canon EF", "RF", "E"], option_renames={"EF": "Canon EF"}),
            ],
        },
    )
    after = await alice.ok("GET", f"/api/things/{lens['id']}")
    assert after["updated_at"] > before["updated_at"]
    events = (await alice.ok("GET", f"/api/things/{lens['id']}/events", limit=1))["items"]
    payload = events[0]["payload"]
    assert payload["reason"] == "option_renamed"
    assert [(c["field"], c["from"], c["to"]) for c in payload["changes"]] == [
        ("Mount", "EF", "Canon EF")
    ]

    # A yes/no turned text: History has both sides' types, to read "true" as Yes.
    flag = await alice.thing("Cap", class_ids=[cls["id"]])
    await alice.ok(
        "PUT",
        f"/api/things/{flag['id']}/fields",
        {"values": [{"field_id": _ids(cls)["Stabilised"], "value": "true"}]},
    )
    now = await alice.ok("GET", f"/api/classes/{cls['id']}")
    await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {
            "name": "Lens",
            "fields": [
                _spec(item, type="text") if item["name"] == "Stabilised" else _spec(item)
                for item in now["fields"]
            ],
        },
    )
    events = (await alice.ok("GET", f"/api/things/{flag['id']}/events", limit=1))["items"]
    payload = events[0]["payload"]
    assert payload["reason"] == "type_changed"
    assert [
        (c["field"], c["from_type"], c["from"], c["type"], c["to"]) for c in payload["changes"]
    ] == [("Stabilised", "boolean", "true", "text", "Yes")]


async def test_an_undo_puts_back_no_value_the_field_no_longer_takes(api_database) -> None:
    alice = await member(api_database, "types-undo")
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "fields": [
                {"name": "Mount", "type": "choice", "options": ["EF", "RF"]},
                {"name": "When", "type": "text"},
            ],
        },
    )
    mount, when = cls["fields"]
    lens = await alice.thing(
        "Lens",
        class_ids=[cls["id"]],
        field_values=[
            {"field_id": mount["id"], "value": "EF"},
            {"field_id": when["id"], "value": "soon"},
        ],
    )

    async def bulk(field_id: str, value: str) -> str:
        edit = {"field_values": [{"field_id": field_id, "value": value}]}
        done = await alice.ok("POST", ROUTE_BULK, {"ids": [lens["id"]], "edit": edit})
        return done["edit_id"]

    # The option it held leaves the list once nothing holds it: no undo brings it back.
    to_rf = await bulk(mount["id"], "RF")
    saved = await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {"name": "Lens", "fields": [_spec(mount, options=["RF"]), _spec(when)]},
    )
    status, body, _ = await alice.call("POST", f"/api/things:bulk-edit/{to_rf}/undo")
    assert status == 409 and body["detail"]["code"] == "thing.bulk_edit_changed"
    assert _value(await alice.ok("GET", f"/api/things/{lens['id']}"), "Mount") == "RF"

    # A text field turned date once every value was one: "soon" is no date to put back.
    to_day = await bulk(when["id"], "2026-11-29")
    mount_now, when_now = saved["fields"]
    await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {"name": "Lens", "fields": [_spec(mount_now), _spec(when_now, type="date")]},
    )
    status, body, _ = await alice.call("POST", f"/api/things:bulk-edit/{to_day}/undo")
    assert status == 409 and body["detail"]["code"] == "thing.bulk_edit_changed"
    assert _value(await alice.ok("GET", f"/api/things/{lens['id']}"), "When") == "2026-11-29"


async def test_imports_leave_out_the_fields_they_cannot_bring_whole(api_database) -> None:
    """Until an import reads a choice's options and these values, it adds none
    of these fields: a choice without its list would hold anything."""

    alice = await member(api_database, "types-import")
    bob = await member(api_database, "types-import-bob")
    cls = await _lens_class(alice)
    ids = _ids(cls)
    await alice.thing(
        "Lens",
        class_ids=[cls["id"]],
        field_values=[
            {"field_id": ids["Mount"], "value": "RF"},
            {"field_id": ids["Notes"], "value": "kept"},
        ],
    )
    export = await fetch_export(alice)
    done = await import_own(api_database, bob, export.raw)
    assert done["status"] == "done"
    (imported,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert [item["name"] for item in imported["fields"]] == ["Notes"]
    lens = (await things_by_name(bob))["Lens"]
    assert _value(lens, "Notes") == "kept"


async def test_a_classes_file_brings_dates_and_yes_nos_and_leaves_choices_out(api_database) -> None:
    """Classes → Export writes what Classes → Import reads: a date or a yes/no
    as it is, a choice not (its options are not in the file yet)."""

    alice = await member(api_database, "types-file")
    bob = await member(api_database, "types-file-bob")
    await alice.ok(
        "POST", "/api/classes", {"name": "Box", "fields": [{"name": "Size", "type": "text"}]}
    )
    await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "fields": [
                {"name": "Got", "type": "date", "follows": {"column": "purchased_at"}},
                {"name": "Serviced", "type": "date", "default": "2026-01-02"},
                {"name": "Mount", "type": "choice", "options": ["EF", "RF"], "default": "RF"},
                {"name": "Sealed", "type": "boolean", "required": True, "default": "true"},
            ],
        },
    )
    file = await alice.ok("GET", "/api/classes/export")
    done = await bob.ok("POST", "/api/classes/import", {"file": file})
    assert sorted(item["name"] for item in done["created"]) == ["Box", "Lens"]
    lens = next(c for c in (await bob.ok("GET", "/api/classes"))["items"] if c["name"] == "Lens")
    assert [(f["name"], f["type"], f["default"]) for f in lens["fields"]] == [
        ("Got", "date", None),
        ("Serviced", "date", "2026-01-02"),
        ("Sealed", "boolean", "true"),
    ]
    assert lens["fields"][0]["follows"]["column"] == "purchased_at"

    def one(field: dict) -> dict:
        return {"kind": "classes", "version": 1, "classes": [{"name": "Cap", "fields": [field]}]}

    # A file made by hand: a choice comes with no list, a default that is no
    # date or yes/no; YAML's own ``true`` is a yes/no's.
    for field in (
        {"name": "Mount", "type": "choice"},
        {"name": "When", "type": "date", "default": "soon"},
        {"name": "Ok", "type": "boolean", "default": "maybe"},
        {"name": "Ok", "type": "number", "default": True},
        {"name": "Ok", "type": "text", "default": True},
    ):
        status, _body, _ = await bob.call("POST", "/api/classes/import", {"file": one(field)})
        assert status == 422, field
    await bob.ok(
        "POST",
        "/api/classes/import",
        {"file": one({"name": "Ok", "type": "boolean", "default": True})},
    )
    cap = next(c for c in (await bob.ok("GET", "/api/classes"))["items"] if c["name"] == "Cap")
    assert [(f["name"], f["default"]) for f in cap["fields"]] == [("Ok", "true")]


async def test_a_classes_file_keeps_a_name_template_without_the_choice_it_leaves_out(
    api_database,
) -> None:
    alice = await member(api_database, "types-file-template")
    bob = await member(api_database, "types-file-template-bob")
    await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "name_template": "{Mount} {class} {Serviced}",
            "fields": [
                {"name": "Mount", "type": "choice", "options": ["EF", "RF"]},
                {"name": "Serviced", "type": "date"},
            ],
        },
    )
    # A choice named like a built-in token leaves that token in: it names the model.
    await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Cap",
            "name_template": "{class} {model}",
            "fields": [{"name": "Model", "type": "choice", "options": ["A", "B"]}],
        },
    )
    file = await alice.ok("GET", "/api/classes/export")
    templates = {item["name"]: item["name_template"] for item in file["classes"]}
    assert templates == {"Cap": "{class} {model}", "Lens": "{class} {Serviced}"}
    await bob.ok("POST", "/api/classes/import", {"file": file})
    imported = {
        c["name"]: c["name_template"] for c in (await bob.ok("GET", "/api/classes"))["items"]
    }
    assert imported == templates


async def test_a_thing_named_by_a_choice_takes_the_renamed_option(api_database) -> None:
    from app.application.things import auto_names

    alice = await member(api_database, "types-auto-name")
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "name_template": "{Mount} {class}",
            "fields": [{"name": "Mount", "type": "choice", "options": ["EF", "RF"]}],
        },
    )
    (mount,) = cls["fields"]
    lens = await alice.ok(
        "POST",
        "/api/things",
        {"class_ids": [cls["id"]], "field_values": [{"field_id": mount["id"], "value": "EF"}]},
    )
    assert lens["name"] == "EF Lens"
    await alice.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {
            "name": "Lens",
            "name_template": "{Mount} {class}",
            "fields": [_spec(mount, options=["Canon EF", "RF"], option_renames={"EF": "Canon EF"})],
        },
    )
    while await auto_names.refresh_stale(api_database.session_factory):
        pass
    assert (await alice.ok("GET", f"/api/things/{lens['id']}"))["name"] == "Canon EF Lens"


async def test_an_import_keeps_the_names_a_template_made_from_fields_it_leaves_out(
    api_database,
) -> None:
    """Until an import brings these fields, a template naming them loses those
    tokens, and a Thing it named keeps the name it came with."""

    alice = await member(api_database, "types-import-names")
    bob = await member(api_database, "types-import-names-bob")
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "name_template": "{Mount} {class} ({Serviced}) {Notes}",
            "fields": [
                {"name": "Mount", "type": "choice", "options": ["EF", "RF"]},
                {"name": "Serviced", "type": "date"},
                {"name": "Notes", "type": "text"},
            ],
        },
    )
    ids = _ids(cls)
    lens = await alice.ok(
        "POST",
        "/api/things",
        {
            "class_ids": [cls["id"]],
            "field_values": [
                {"field_id": ids["Mount"], "value": "EF"},
                {"field_id": ids["Serviced"], "value": "2026-11-29"},
                {"field_id": ids["Notes"], "value": "kept"},
            ],
        },
    )
    assert lens["name"] == "EF Lens (2026-11-29) kept"
    await import_own(api_database, bob, (await fetch_export(alice)).raw)
    (imported,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert imported["name_template"] == "{class} {Notes}"
    assert imported["name_template_unknown"] == []
    there = (await things_by_name(bob))["EF Lens (2026-11-29) kept"]
    assert there["name_is_auto"] is False


async def test_a_template_without_a_fields_tokens_keeps_no_brackets_or_separators_of_them() -> None:
    from app.contracts.name_templates import without_tokens

    assert without_tokens("{class} ({Mount})", ["mount"]) == "{class}"
    assert without_tokens("{Mount} - {class}", ["Mount"]) == "{class}"
    assert without_tokens("{Mount}", ["Mount"]) is None
    # A built-in token wins over a field of the same name: it stays.
    assert without_tokens("{class} {model} {serial}", ["Model"]) == "{class} {model} {serial}"
    assert without_tokens("{class} {maker}", ["Class"]) == "{class} {maker}"
