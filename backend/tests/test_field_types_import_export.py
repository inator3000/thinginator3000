"""Dates, choices and yes/nos through Settings → Export and back in: the
fields, a choice's options and every value, as a Thing's form reads them."""

from __future__ import annotations

import pytest

from tests.export_support import (
    fetch_export,
    import_own,
    own_zip,
    things_by_name,
    upload_own,
    warning_counts,
)
from tests.homebox_support import run_queued_import
from tests.test_builtin_fields import _values, _with_field
from tests.things_support import member

pytestmark = pytest.mark.asyncio

LENS_FIELDS = [
    {"name": "Serviced", "type": "date", "required": True},
    {"name": "Mount", "type": "choice", "options": ["EF", "RF", "E"]},
    {"name": "Stabilised", "type": "boolean"},
    {"name": "Notes", "type": "text"},
]


def _value(thing: dict, name: str) -> str | None:
    for applied in thing["applied_classes"]:
        for item in applied["fields"]:
            if item["name"] == name:
                return item["value"]
    raise AssertionError(name)


def _shape(cls: dict) -> list[tuple]:
    return [(f["name"], f["type"], f["required"], f["options"]) for f in cls["fields"]]


async def _lens(alice, values: dict[str, str], name: str = "Lens") -> dict:
    classes = (await alice.ok("GET", "/api/classes"))["items"]
    cls = next(c for c in classes if c["name"] == "Lens")
    ids = {f["name"]: f["id"] for f in cls["fields"]}
    return await alice.thing(
        name,
        class_ids=[cls["id"]],
        field_values=[{"field_id": ids[k], "value": v} for k, v in values.items()],
    )


async def test_an_export_brings_back_dates_choices_and_yes_nos(api_database) -> None:
    alice = await member(api_database, "io-types")
    bob = await member(api_database, "io-types-bob")
    await alice.ok("POST", "/api/classes", {"name": "Lens", "fields": LENS_FIELDS})
    await _lens(
        alice,
        {"Serviced": "2026-11-29", "Mount": "RF", "Stabilised": "yes", "Notes": "kept"},
    )
    await _lens(alice, {"Stabilised": "no"}, name="Old lens")
    grade = await _with_field(alice, "details", "Grade", type="choice", options=["A", "B"])
    camera = await alice.thing("Camera", manufacturer="Sony")
    await alice.ok(
        "PUT",
        f"/api/things/{camera['id']}/fields",
        {"values": [{"field_id": grade, "value": "b"}]},
    )

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)
    assert done["status"] == "done"
    assert warning_counts(done["preview"]["warnings"]) == {}

    (lens_class,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert _shape(lens_class) == [
        ("Serviced", "date", True, []),
        ("Mount", "choice", False, ["EF", "RF", "E"]),
        ("Stabilised", "boolean", False, []),
        ("Notes", "text", False, []),
    ]
    things = await things_by_name(bob)
    lens = things["Lens"]
    assert [_value(lens, n) for n in ("Serviced", "Mount", "Stabilised", "Notes")] == [
        "2026-11-29",
        "RF",
        "true",
        "kept",
    ]
    assert _value(things["Old lens"], "Stabilised") == "false"
    assert _value(things["Old lens"], "Mount") is None
    assert _values(things["Camera"], "details")["Grade"] == "B"


async def test_an_import_puts_a_choice_into_a_class_here_that_has_its_options(
    api_database,
) -> None:
    """A Lens here whose Mount lists every option of the export's (in any case)
    takes its values, spelt as here; one that lacks an option is another field."""

    alice = await member(api_database, "io-merge")
    bob = await member(api_database, "io-merge-bob")
    carol = await member(api_database, "io-merge-carol")
    await alice.ok("POST", "/api/classes", {"name": "Lens", "fields": LENS_FIELDS})
    await _lens(alice, {"Mount": "EF"})
    export = (await fetch_export(alice)).raw

    mount = {"name": "Mount", "type": "choice", "options": ["M42", "ef", "RF", "E"]}
    await bob.ok("POST", "/api/classes", {"name": "Lens", "fields": [mount]})
    await import_own(api_database, bob, export)
    (lens_class,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert [f["name"] for f in lens_class["fields"]] == ["Mount", "Serviced", "Stabilised", "Notes"]
    assert _value((await things_by_name(bob))["Lens"], "Mount") == "ef"

    fewer = {"name": "Mount", "type": "choice", "options": ["EF", "RF"]}
    await carol.ok("POST", "/api/classes", {"name": "Lens", "fields": [fewer]})
    done = await import_own(api_database, carol, export)
    (row,) = [r for r in done["preview"]["additions"] if r.get("field_name") == "Mount"]
    assert (row["why"], row["missing_options"], row["can_add"]) == ("options", ["E"], False)
    classes = {c["name"]: c for c in (await carol.ok("GET", "/api/classes"))["items"]}
    assert classes["Lens"]["fields"][0]["options"] == ["EF", "RF"]
    lens = (await things_by_name(carol))["Lens"]
    assert _value(lens, "Mount") is None
    # The value goes with its own list to Imported extras.
    (extras,) = [f for f in classes[done["preview"]["extras_name"]]["fields"]]
    assert (extras["type"], extras["options"]) == ("choice", ["EF", "RF", "E"])
    assert _value(lens, extras["name"]) == "EF"


async def test_a_list_naming_a_skipped_choice_says_it_finds_the_one_here(api_database) -> None:
    alice = await member(api_database, "io-skip-list")
    dave = await member(api_database, "io-skip-list-dave")
    await alice.ok("POST", "/api/classes", {"name": "Lens", "fields": LENS_FIELDS})
    await _lens(alice, {"Mount": "E"})
    await alice.ok("POST", "/api/lists", {"name": "Sony", "q": "lens.mount:e", "view": "table"})
    fewer = {"name": "Mount", "type": "choice", "options": ["EF", "RF"]}
    await dave.ok("POST", "/api/classes", {"name": "Lens", "fields": [fewer]})

    status, created = await upload_own(dave, (await fetch_export(alice)).raw)
    assert status == 201
    (row,) = [r for r in created["preview"]["additions"] if r["field_name"] == "Mount"]
    assert row["why"] == "options"
    choices = {"fields": {row["ref"]: "skip"}}
    await dave.ok("POST", f"/api/imports/{created['id']}/start", {"choices": choices})
    assert await run_queued_import(api_database)
    done = await dave.ok("GET", f"/api/imports/{created['id']}")
    said = [w["message"] for w in done["result"]["warnings"] if w["code"] == "list_field_skipped"]
    assert said == [
        (
            "Sony: it names lens.mount, which was left out: it finds this workspace's own field "
            "of that name"
        )
    ]


async def test_a_hand_made_export_leaves_out_what_these_fields_cannot_hold(api_database) -> None:
    bob = await member(api_database, "io-bad")
    fields = [
        {"id": "f1", "name": "When", "type": "date"},
        {"id": "f2", "name": "Mount", "type": "choice", "options": ["EF", " RF ", "ef", "", 3]},
        {"id": "f3", "name": "Ok", "type": "boolean"},
        # A choice with nothing to choose from is left out, with its values.
        {"id": "f4", "name": "Grade", "type": "choice", "options": ["x" * 65]},
        {"id": "f5", "name": "Size", "type": "choice"},
    ]

    def thing(ref: str, name: str, values: dict) -> dict:
        return {
            "id": ref,
            "name": name,
            "classes": ["c1"],
            "values": [{"field": k, "text": v} for k, v in values.items()],
        }

    things = [
        thing("t1", "Good", {"f1": " 2026-02-28 ", "f2": "rf", "f3": "YES"}),
        thing("t2", "Bad", {"f1": "2026-02-30", "f2": "E", "f3": "maybe", "f4": "x", "f5": "S"}),
        thing("t3", "Odd", {"f1": "29.11.2026", "f3": "1"}),
    ]
    data = own_zip(things, classes=[{"id": "c1", "name": "Lens", "fields": fields}])
    done = await import_own(api_database, bob, data)

    assert warning_counts(done["preview"]["warnings"]) == {
        "field_left_out": 2,
        "value_left_out": 7,
    }
    (lens_class,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert [(f["name"], f["options"]) for f in lens_class["fields"]] == [
        ("When", []),
        ("Mount", ["EF", "RF"]),
        ("Ok", []),
    ]
    stored = await things_by_name(bob)
    assert [_value(stored["Good"], n) for n in ("When", "Mount", "Ok")] == [
        "2026-02-28",
        "RF",
        "true",
    ]
    for name in ("Bad", "Odd"):
        assert [_value(stored[name], n) for n in ("When", "Mount", "Ok")] == [None, None, None]


async def test_an_import_keeps_the_names_a_template_made_from_a_field_it_leaves_out(
    api_database,
) -> None:
    """A choice that comes without its options is left out: a template naming
    it loses that token, and a Thing it named keeps the name it came with."""

    alice = await member(api_database, "io-names")
    bob = await member(api_database, "io-names-bob")
    await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Lens", "name_template": "{Mount} {class} {Notes}", "fields": LENS_FIELDS},
    )
    classes = (await alice.ok("GET", "/api/classes"))["items"]
    ids = {f["name"]: f["id"] for f in classes[0]["fields"]}
    made = await alice.ok(
        "POST",
        "/api/things",
        {
            "class_ids": [classes[0]["id"]],
            "field_values": [
                {"field_id": ids["Mount"], "value": "EF"},
                {"field_id": ids["Notes"], "value": "kept"},
            ],
        },
    )
    assert made["name"] == "EF Lens kept"
    export = await fetch_export(alice)
    document = export.document
    for item in document["classes"][0]["fields"]:
        item.pop("options", None)
    data = own_zip(document["things"], classes=document["classes"])
    await import_own(api_database, bob, data)

    (imported,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert imported["name_template"] == "{class} {Notes}"
    assert (await things_by_name(bob))["EF Lens kept"]["name_is_auto"] is False


# -- Classes → Export and Import -------------------------------------------------


async def test_a_classes_file_brings_choices_with_their_options(api_database) -> None:
    """A file with a choice is version 3 (an older Thinginator names it rather
    than refusing ``options``); one without stays 1 or 2."""

    alice = await member(api_database, "file-choice")
    bob = await member(api_database, "file-choice-bob")
    await alice.ok(
        "POST", "/api/classes", {"name": "Box", "fields": [{"name": "Size", "type": "text"}]}
    )
    assert (await alice.ok("GET", "/api/classes/export"))["version"] == 1
    await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Lens",
            "name_template": "{Mount} {class}",
            "fields": [
                {"name": "Got", "type": "date", "follows": {"column": "purchased_at"}},
                {"name": "Serviced", "type": "date", "default": "2026-01-02"},
                {"name": "Mount", "type": "choice", "options": ["EF", "RF"], "default": "RF"},
                {"name": "Sealed", "type": "boolean", "required": True, "default": "true"},
            ],
        },
    )
    await _with_field(alice, "details", "Grade", type="choice", options=["A", "B"])
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")
    assert file["version"] == 3

    await bob.ok("POST", "/api/classes/import", {"file": file, "builtin_order": True})
    classes = {c["name"]: c for c in (await bob.ok("GET", "/api/classes"))["items"]}
    lens = classes["Lens"]
    assert lens["name_template"] == "{Mount} {class}"
    assert [(f["name"], f["type"], f["default"], f["options"]) for f in lens["fields"]] == [
        ("Got", "date", None, []),
        ("Serviced", "date", "2026-01-02", []),
        ("Mount", "choice", "RF", ["EF", "RF"]),
        ("Sealed", "boolean", "true", []),
    ]
    assert lens["fields"][0]["follows"]["column"] == "purchased_at"
    builtin = (await bob.ok("GET", "/api/classes/builtin"))["items"]
    details = next(item for item in builtin if item["key"] == "details")
    assert [(f["name"], f["options"]) for f in details["custom_fields"]] == [("Grade", ["A", "B"])]
    # Read back, the file is the one it came from.
    assert await bob.ok("GET", "/api/classes/export", builtin_order="true") == file


async def test_a_built_in_choice_here_is_the_files_when_it_has_all_its_options(
    api_database,
) -> None:
    alice = await member(api_database, "file-grade")
    await _with_field(alice, "details", "Grade", type="choice", options=["A", "B"])
    file = await alice.ok("GET", "/api/classes/export", builtin_order="true")

    async def state(name: str, options: list[str]) -> tuple:
        here = await member(api_database, name)
        await _with_field(here, "details", "Grade", type="choice", options=options)
        preview = await here.ok("POST", "/api/classes/import/preview", {"file": file})
        details = next(e for e in preview["builtin"] if e["block"] == "details")
        (grade,) = [f for f in details["fields"] if f["name"] == "Grade"]
        return grade["state"], grade["reason"]

    assert (await state("file-grade-more", ["c", "b", "a"]))[0] == "here"
    assert await state("file-grade-fewer", ["A"]) == (
        "clash",
        "Details has a choice field Grade without B",
    )


async def test_a_hand_made_classes_file_gives_a_choice_its_options_once(api_database) -> None:
    bob = await member(api_database, "file-choice-bad")

    def one(field: dict) -> dict:
        return {"kind": "classes", "version": 3, "classes": [{"name": "Cap", "fields": [field]}]}

    for field in (
        {"name": "Mount", "type": "choice"},
        {"name": "Mount", "type": "choice", "options": []},
        {"name": "Mount", "type": "choice", "options": ["EF", "ef"]},
        {"name": "Mount", "type": "choice", "options": [f"o{n}" for n in range(101)]},
        {"name": "Mount", "type": "choice", "options": ["x" * 65]},
        {"name": "Mount", "type": "choice", "options": ["EF"], "default": "RF"},
        {"name": "Size", "type": "text", "options": ["S"]},
    ):
        status, _body, _ = await bob.call("POST", "/api/classes/import", {"file": one(field)})
        assert status == 422, field
    assert (await bob.ok("GET", "/api/classes"))["items"] == []

    field = {"name": "Mount", "type": "choice", "options": [" EF ", "RF"], "default": "rf"}
    await bob.ok("POST", "/api/classes/import", {"file": one(field)})
    (cap,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert [(f["options"], f["default"]) for f in cap["fields"]] == [(["EF", "RF"], "RF")]


# -- the list's CSV ----------------------------------------------------------------


async def test_a_lists_csv_has_a_day_a_yes_or_no_and_the_option(api_database) -> None:
    import csv
    import io

    alice = await member(api_database, "csv-types")
    await alice.ok("POST", "/api/classes", {"name": "Lens", "fields": LENS_FIELDS})
    await _lens(alice, {"Serviced": "2026-11-29", "Mount": "rf", "Stabilised": "yes"})
    await _lens(alice, {"Stabilised": "no"}, name="Old lens")
    await _lens(alice, {}, name="New lens")

    columns = ["name", "lens.serviced", "lens.mount", "lens.stabilised"]
    path = "/api/things.csv?q=class:lens&" + "&".join(f"columns={c}" for c in columns)
    status, _headers, raw = await alice.download(path)
    assert status == 200
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    got = {
        row["Name"]: (row["Lens · Serviced"], row["Lens · Mount"], row["Lens · Stabilised"])
        for row in rows
    }
    assert got == {
        "Lens": ("2026-11-29", "RF", "Yes"),
        "Old lens": ("", "", "No"),
        "New lens": ("", "", ""),
    }
