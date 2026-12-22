"""A workspace's label templates: every member reads them and prints with
them, owners and editors add, change and delete them and choose the template
each label size starts with. A definition that does not hold is a 422 with
every problem and where it is; another workspace's template answers like
one that never existed.

Every API test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

SHELF = {
    "name": "Shelf label",
    "size": "12x40",
    "items": [
        {"qrcode": {"x": 0, "y": 0, "size": 12}},
        {"text": "{name}", "x": 13, "y": 1, "font": 9, "lines": 2},
        {"text": "{code} · {place}", "x": 13, "y": 8, "font": 7},
    ],
}


def _named(name: str, **changes) -> dict:
    return {**SHELF, "name": name, **changes}


def _problems(reply: dict) -> list[tuple[tuple, str]]:
    return [(tuple(one["loc"]), one["msg"]) for one in reply["detail"]]


async def test_a_template_is_added_read_changed_and_deleted(api_database) -> None:
    alice = await member(api_database, "alice")
    assert await alice.ok("GET", "/api/label-templates") == {"items": [], "defaults": {}}

    created = await alice.ok("POST", "/api/label-templates", {"definition": SHELF})
    assert (created["name"], created["size"], created["definition"]) == (
        "Shelf label",
        "12x40",
        SHELF,
    )
    drawer = await alice.ok(
        "POST",
        "/api/label-templates",
        {
            "definition": _named(
                "  Drawer  ", size="15 × 30", items=[{"text": "{name}", "x": 1, "y": 1}]
            )
        },
    )
    assert (drawer["name"], drawer["size"]) == ("Drawer", "15x30"), "trimmed, size as 15x30"

    listed = await alice.ok("GET", "/api/label-templates")
    assert [one["name"] for one in listed["items"]] == ["Drawer", "Shelf label"], "by name"

    changed = await alice.ok(
        "PUT", f"/api/label-templates/{created['id']}", {"definition": _named("Shelf, big")}
    )
    assert (changed["id"], changed["name"]) == (created["id"], "Shelf, big")

    status, body, _ = await alice.call("DELETE", f"/api/label-templates/{created['id']}")
    assert status == 204, body
    listed = await alice.ok("GET", "/api/label-templates")
    assert [one["name"] for one in listed["items"]] == ["Drawer"]
    status, body, _ = await alice.call("DELETE", f"/api/label-templates/{created['id']}")
    assert (status, body["detail"]["code"]) == (404, "label_template.not_found")


async def test_names_are_one_per_workspace_whatever_their_case(api_database) -> None:
    alice = await member(api_database, "alice")
    shelf = await alice.ok("POST", "/api/label-templates", {"definition": SHELF})
    status, body, _ = await alice.call(
        "POST", "/api/label-templates", {"definition": _named("SHELF LABEL")}
    )
    assert (status, body["detail"]["code"]) == (409, "label_template.name_taken")
    other = await alice.ok("POST", "/api/label-templates", {"definition": _named("Other")})
    status, body, _ = await alice.call(
        "PUT", f"/api/label-templates/{other['id']}", {"definition": _named("shelf label")}
    )
    assert (status, body["detail"]["code"]) == (409, "label_template.name_taken")
    # Its own name, in another case, is free to it.
    await alice.ok(
        "PUT", f"/api/label-templates/{shelf['id']}", {"definition": _named("SHELF label")}
    )
    # Another workspace may use the name.
    bob = await member(api_database, "bob")
    await bob.ok("POST", "/api/label-templates", {"definition": SHELF})


@pytest.mark.parametrize(
    ("change", "where", "message"),
    [
        (
            {"items": [{"text": "{name}", "x": 41, "y": 1}]},
            ("items", 0, "x"),
            "x 41 mm is outside a 40 mm label",
        ),
        (
            {"items": [{"qrcode": {"x": 30, "y": 0, "size": 12}}]},
            ("items", 0, "qrcode", "size"),
            "the code ends at 42 mm, past the 40 mm label",
        ),
        (
            {"items": [{"text": "{name}", "x": 1, "y": 6, "font": 12, "lines": 2}]},
            ("items", 0, "font"),
            "the text ends at 16.16 mm, past the 12 mm label: a smaller font or fewer lines",
        ),
        (
            {"items": [{"barcode": "{code}", "x": 1, "y": 1}]},
            ("items", 0),
            "an item is one of qrcode, text, line, rect",
        ),
        (
            {"items": [{"text": "{colour}", "x": 1, "y": 1}]},
            ("items", 0, "text"),
            (
                "unknown field {colour}: use {code}, {name}, {place}, {path}, {class}, "
                "{bought} or {field:Field name}"
            ),
        ),
        (
            {"items": [{"text": "{name", "x": 1, "y": 1}]},
            ("items", 0, "text"),
            "a { without its }: write {{ for a brace",
        ),
        (
            {"items": [{"text": "{name}", "x": "1", "y": 1}]},
            ("items", 0, "x"),
            "x is a number of mm, as 2 or 1.5",
        ),
        ({"size": "12 by 40"}, ("size",), "size is across × along the tape in mm"),
        ({"size": "2x40"}, ("size",), "size is across × along the tape in mm"),
        ({"name": "  "}, ("name",), "name: give the template a name"),
        ({"items": []}, ("items",), "items: what is on the label"),
        (
            {"colour": "red"},
            ("colour",),
            "unknown key “colour”: a template has name, size, repeat, items",
        ),
    ],
)
async def test_a_definition_that_does_not_hold_is_refused_with_where(
    api_database, change, where, message
) -> None:
    alice = await member(api_database, "alice")
    status, body, _ = await alice.call(
        "POST", "/api/label-templates", {"definition": {**SHELF, **change}}
    )
    assert status == 422, body
    ((loc, msg),) = _problems(body)
    assert loc == ("body", "definition", *where)
    assert msg.startswith(message), msg
    assert (await alice.ok("GET", "/api/label-templates"))["items"] == [], "nothing kept"


async def test_a_template_is_kept_for_a_label_wider_and_longer_than_one_printer_takes(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    for size in ("60x40", "12x1000"):
        created = await alice.ok(
            "POST", "/api/label-templates", {"definition": _named(f"Big {size}", size=size)}
        )
        assert created["size"] == size
    status, body, _ = await alice.call(
        "POST", "/api/label-templates", {"definition": _named("Too long", size="12x1001")}
    )
    assert status == 422, body
    assert _problems(body) == [
        (
            ("body", "definition", "size"),
            "size is across × along the tape in mm, as 12x40: 5 to 1000 across, 10 to 1000 along",
        )
    ]


async def test_every_problem_comes_back_at_once_and_a_change_keeps_the_template(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    shelf = await alice.ok("POST", "/api/label-templates", {"definition": SHELF})
    bad = _named(
        "Shelf label",
        items=[
            {"qrcode": {"x": 0, "y": 0, "size": 12}},
            {"text": "{nam}", "x": 13, "y": 1, "align": "middle"},
            {"text": "{code}", "x": 13, "qrcode": None},
            {"rect": None, "x": 0, "y": 0, "w": 41, "h": 2, "colour": "red"},
        ],
    )
    status, body, _ = await alice.call(
        "PUT", f"/api/label-templates/{shelf['id']}", {"definition": bad}
    )
    assert status == 422, body
    assert [loc for loc, _msg in _problems(body)] == [
        ("body", "definition", "items", 1, "text"),
        ("body", "definition", "items", 1, "align"),
        ("body", "definition", "items", 2),
        ("body", "definition", "items", 3, "colour"),
        ("body", "definition", "items", 3, "w"),
    ]
    assert (await alice.ok("GET", "/api/label-templates"))["items"][0]["definition"] == SHELF


async def test_an_editor_changes_them_and_a_viewer_prints_with_them(api_database) -> None:
    alice = await member(api_database, "owner")
    shelf = await alice.ok("POST", "/api/label-templates", {"definition": SHELF})
    editor = await _joined(api_database, alice, "editor", "editor")
    viewer = await _joined(api_database, alice, "viewer", "viewer")

    status, body = await editor("POST", "/api/label-templates", {"definition": _named("Box")})
    assert status == 201, body
    status, body = await editor(
        "PUT", "/api/label-template-defaults", {"size": "12x40", "template": shelf["id"]}
    )
    assert (status, body["defaults"]) == (200, {"12x40": shelf["id"]})

    status, body = await viewer("GET", "/api/label-templates")
    assert status == 200 and [one["name"] for one in body["items"]] == ["Box", "Shelf label"]
    assert body["defaults"] == {"12x40": shelf["id"]}
    for method, path, payload in (
        ("POST", "/api/label-templates", {"definition": _named("Mine")}),
        ("PUT", f"/api/label-templates/{shelf['id']}", {"definition": _named("Mine")}),
        ("DELETE", f"/api/label-templates/{shelf['id']}", None),
        ("PUT", "/api/label-template-defaults", {"size": "12x40", "template": None}),
    ):
        status, body = await viewer(method, path, payload)
        assert status == 403, (method, path, body)
    assert len((await alice.ok("GET", "/api/label-templates"))["items"]) == 2


async def test_another_workspaces_template_is_none_to_it(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    shelf = await alice.ok("POST", "/api/label-templates", {"definition": SHELF})
    assert (await bob.ok("GET", "/api/label-templates"))["items"] == []

    def calls(template_id: str):
        return (
            ("PUT", f"/api/label-templates/{template_id}", {"definition": _named("Bob's")}),
            ("DELETE", f"/api/label-templates/{template_id}", None),
            ("PUT", "/api/label-template-defaults", {"size": "12x40", "template": template_id}),
        )

    for alices, never in zip(calls(shelf["id"]), calls(str(uuid4())), strict=True):
        replies = [(await bob.call(*one))[:2] for one in (alices, never)]
        codes = [(status, body["detail"]["code"]) for status, body in replies]
        assert codes == [(404, "label_template.not_found")] * 2, alices
    assert (await alice.ok("GET", "/api/label-templates"))["items"][0]["definition"] == SHELF


async def test_each_size_starts_with_its_default_template(api_database) -> None:
    alice = await member(api_database, "alice")
    shelf = await alice.ok("POST", "/api/label-templates", {"definition": SHELF})
    put = "/api/label-template-defaults"

    reply = await alice.ok("PUT", put, {"size": "12x30", "template": "builtin:big-code"})
    assert reply["defaults"] == {"12x30": "builtin:big-code"}
    reply = await alice.ok("PUT", put, {"size": "12 × 40", "template": shelf["id"]})
    assert reply["defaults"] == {"12x30": "builtin:big-code", "12x40": shelf["id"]}
    assert [one["name"] for one in reply["items"]] == ["Shelf label"]
    reply = await alice.ok("PUT", put, {"size": "12x30", "template": "builtin:qr-code-3"})
    assert reply["defaults"]["12x30"] == "builtin:qr-code-3", "replaced"

    for body, message in (
        ({"size": "12x22", "template": shelf["id"]}, "is drawn for 12x40 labels, not 12x22"),
        ({"size": "12x40", "template": "builtin:barcode"}, "No built-in template “barcode”"),
        ({"size": "12x40", "template": "shelf"}, "template is builtin:<id> or a template's id"),
        ({"size": "1x40", "template": "builtin:qr-code"}, "size is across × along"),
    ):
        status, reply, _ = await alice.call("PUT", put, body)
        assert status == 422 and message in reply["detail"]["message"], (body, reply)

    # Null: the size starts with the built-in "QR + code" again.
    reply = await alice.ok("PUT", put, {"size": "12x30", "template": None})
    assert reply["defaults"] == {"12x40": shelf["id"]}

    # Redrawn for another size, it stops being 12x40's default; deleted, too.
    await alice.ok(
        "PUT",
        f"/api/label-templates/{shelf['id']}",
        {"definition": _named("Shelf label", size="15x40")},
    )
    assert (await alice.ok("GET", "/api/label-templates"))["defaults"] == {}
    await alice.ok("PUT", put, {"size": "15x40", "template": shelf["id"]})
    await alice.call("DELETE", f"/api/label-templates/{shelf['id']}")
    assert (await alice.ok("GET", "/api/label-templates"))["defaults"] == {}


async def test_a_sheet_stock_starts_with_any_template_last_chosen_for_it(api_database) -> None:
    # Sheets & PDF scales a template to the sheet's label, so a stock
    # (``sheet:a4-3x8``) takes one of any size, and keeps it when it is
    # redrawn for another; deleted, the stock starts with its built-in again.
    alice = await member(api_database, "alice")
    shelf = await alice.ok("POST", "/api/label-templates", {"definition": SHELF})
    put = "/api/label-template-defaults"

    reply = await alice.ok("PUT", put, {"size": "sheet:a4-3x8", "template": shelf["id"]})
    assert reply["defaults"] == {"sheet:a4-3x8": shelf["id"]}
    await alice.ok("PUT", put, {"size": "sheet:a4-cut", "template": "builtin:qr-code"})
    await alice.ok("PUT", put, {"size": "12x40", "template": shelf["id"]})

    await alice.ok(
        "PUT",
        f"/api/label-templates/{shelf['id']}",
        {"definition": _named("Shelf label", size="15x40")},
    )
    assert (await alice.ok("GET", "/api/label-templates"))["defaults"] == {
        "sheet:a4-3x8": shelf["id"],
        "sheet:a4-cut": "builtin:qr-code",
    }, "the label size's default goes with the old size, the sheet's stays"

    for size in ("sheet:", "sheet:A4 3×8", "sheet:a4-3x8-and-more", "roll:12x40"):
        status, reply, _ = await alice.call("PUT", put, {"size": size, "template": None})
        assert status == 422, (size, reply)

    await alice.call("DELETE", f"/api/label-templates/{shelf['id']}")
    assert (await alice.ok("GET", "/api/label-templates"))["defaults"] == {
        "sheet:a4-cut": "builtin:qr-code"
    }


async def test_a_template_is_kept_as_checked_not_as_padded(api_database) -> None:
    # Spaces round a name and zeros before a size's numbers read as the same
    # name and size; what is kept (and listed to every print dialog) is the
    # name and size as read, not the padding sent.
    alice = await member(api_database, "alice")
    padded = _named(" " * 5000 + "Padded" + " " * 5000, size="0" * 3000 + "12x" + "0" * 3000 + "40")
    created = await alice.ok("POST", "/api/label-templates", {"definition": padded})
    assert (created["definition"]["name"], created["definition"]["size"]) == ("Padded", "12x40")
    changed = await alice.ok(
        "PUT",
        f"/api/label-templates/{created['id']}",
        {"definition": {**padded, "size": " 15 × 30 "}},
    )
    assert (changed["definition"]["name"], changed["definition"]["size"]) == ("Padded", "15x30")
    listed = await alice.ok("GET", "/api/label-templates")
    assert [(one["definition"]["name"], one["definition"]["size"]) for one in listed["items"]] == [
        ("Padded", "15x30")
    ]


async def test_a_workspace_holds_at_most_its_limit(api_database, monkeypatch) -> None:
    from app.application.label_templates import commands

    monkeypatch.setattr(commands, "MAX_TEMPLATES", 2)
    alice = await member(api_database, "alice")
    for name in ("One", "Two"):
        await alice.ok("POST", "/api/label-templates", {"definition": _named(name)})
    status, body, _ = await alice.call(
        "POST", "/api/label-templates", {"definition": _named("Three")}
    )
    assert (status, body["detail"]["code"]) == (409, "label_template.limit")


@pytest.mark.parametrize(
    ("change", "at"),
    [
        ({"name": "Box\x00"}, ("name",)),
        ({"name": "Box\ud800"}, ("name",)),
        ({"name": "Box\nlid"}, ("name",)),
        ({"items": [{"text": "a\x00", "x": 1, "y": 1}]}, ("items", 0, "text")),
        ({"items": [{"text": "a\ud800", "x": 1, "y": 1}]}, ("items", 0, "text")),
        ({"items": [{"text": "{field:\x00}", "x": 1, "y": 1}]}, ("items", 0, "text")),
        ({"items": [{"text": "{\ud800}", "x": 1, "y": 1}]}, ("items", 0, "text")),
    ],
)
async def test_text_no_label_can_print_is_a_problem_at_its_place(
    api_database, change: dict, at: tuple
) -> None:
    alice = await member(api_database, "label-control")
    definition = {"name": "Box", "size": "12x40", "items": [{"text": "{name}", "x": 1, "y": 1}]}
    status, body, _ = await alice.call(
        "POST", "/api/label-templates", {"definition": {**definition, **change}}
    )
    assert status == 422, body
    assert [loc for loc, _msg in _problems(body)] == [("body", "definition", *at)]


async def test_a_key_that_is_no_text_is_a_problem_too(api_database) -> None:
    alice = await member(api_database, "label-key")
    for definition in (
        {**SHELF, "a\ud800": 1},
        {**SHELF, "items": [{"text": "a", "x": 1, "y": 1, "b\ud800": 1}]},
        {**SHELF, "items": [{"c\ud800": {}}]},
    ):
        status, body, _ = await alice.call(
            "POST", "/api/label-templates", {"definition": definition}
        )
        assert status == 422, body
        assert _problems(body)


async def test_a_label_text_keeps_its_line_breaks(api_database) -> None:
    alice = await member(api_database, "label-lines")
    items = [{"text": "{name}\nshelf", "x": 1, "y": 1, "lines": 2}]
    made = await alice.ok(
        "POST",
        "/api/label-templates",
        {"definition": {"name": "Box", "size": "12x40", "items": items}},
    )
    assert made["definition"]["items"][0]["text"] == "{name}\nshelf"
