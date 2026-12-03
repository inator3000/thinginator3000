"""``GET /things?q=`` with the search language (docs/reference/query-language.md) through
the real app: what each operator keeps, empty and filled fields and slots,
OR and groups, free words in field values, workspaces, and 422 for a query
that cannot be read.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import select

from db.models import Thing, ThingFieldValue
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _homelab(alice, api_database) -> dict:
    """GPU (VRAM number in GB); Server (Motherboard text, Manual url, GPU slot).

    - eva-01: Server, motherboard "ASUS ROG X670", manual, GPU slot holds RTX 4090 (24 GB)
    - eva-02: Server, no motherboard value at all
    - eva-03: Server, motherboard stored as ''
    - eva-04: Server, motherboard row whose text is NULL
    - eva-05: Server, motherboard "Supermicro H12", GPU slot empty
    - RTX 3060: GPU, 12 GB, wanted
    - Arc A380: GPU, no VRAM value
    - Motherboard box: no class, maker Asus
    """

    gpu = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "GPU", "fields": [{"name": "VRAM", "type": "number", "unit": "GB"}]},
    )
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "Motherboard", "type": "text"},
                {"name": "Manual", "type": "url"},
                {"name": "GPU", "type": "item"},
            ],
        },
    )
    f = {item["name"]: item["id"] for item in server["fields"]}
    vram = gpu["fields"][0]["id"]

    def board(value: str) -> list[dict]:
        return [{"field_id": f["Motherboard"], "value": value}]

    eva1 = await alice.thing(
        "eva-01",
        class_ids=[server["id"]],
        field_values=board("ASUS ROG X670")
        + [{"field_id": f["Manual"], "value": "https://asus.test/rog-x670"}],
    )
    await alice.thing(
        "RTX 4090",
        parent_id=eva1["id"],
        slot_field_id=f["GPU"],
        class_ids=[gpu["id"]],
        field_values=[{"field_id": vram, "value": "24"}],
    )
    await alice.thing("eva-02", class_ids=[server["id"]])
    eva3 = await alice.thing("eva-03", class_ids=[server["id"]])
    eva4 = await alice.thing("eva-04", class_ids=[server["id"]])
    await alice.thing("eva-05", class_ids=[server["id"]], field_values=board("Supermicro H12"))
    await alice.thing(
        "RTX 3060",
        status="wanted",
        class_ids=[gpu["id"]],
        field_values=[{"field_id": vram, "value": "12"}],
    )
    await alice.thing("Arc A380", class_ids=[gpu["id"]])
    await alice.thing("Motherboard box", manufacturer="Asus", tags=["boxes"])

    # Rows the API itself does not write, but older data and imports may hold.
    async with api_database.session_factory() as db:
        workspace_id = await _workspace_of(db, eva3["id"])
        for thing, text in ((eva3, ""), (eva4, None)):
            db.add(
                ThingFieldValue(
                    workspace_id=workspace_id,
                    thing_id=UUID(thing["id"]),
                    field_id=UUID(f["Motherboard"]),
                    text_value=text,
                )
            )
        await db.commit()
    return {"gpu": gpu, "server": server}


async def _workspace_of(db, thing_id: str) -> UUID:
    return (
        await db.execute(select(Thing.workspace_id).where(Thing.id == UUID(thing_id)))
    ).scalar_one()


async def _names(alice, q: str) -> list[str]:
    page = await alice.ok("GET", "/api/things", q=q, limit=200)
    assert page["total"] == len(page["items"])
    return sorted(item["name"] for item in page["items"])


async def _invalid(alice, q: str) -> tuple[str, str]:
    """The 422's message and the part of ``q`` it points at."""

    status, body, _ = await alice.call("GET", "/api/things", q=q)
    assert status == 422, (q, status, body)
    detail = body["detail"]
    assert detail["code"] == "thing.query_invalid"
    return detail["message"], q[detail["params"]["start"] : detail["params"]["end"]]


SERVERS = ["eva-01", "eva-02", "eva-03", "eva-04", "eva-05"]
EVERYTHING = sorted([*SERVERS, "RTX 4090", "RTX 3060", "Arc A380", "Motherboard box"])


async def test_text_field_has_is_and_is_not(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    # ``:`` has the text anywhere, in any case; the field implies the class.
    assert await _names(alice, "server.motherboard:rog") == ["eva-01"]
    assert await _names(alice, "Server.MOTHERBOARD:asus") == ["eva-01"]
    # ``=`` is the whole value, in any case.
    assert await _names(alice, "server.motherboard=rog") == []
    assert await _names(alice, "server.motherboard='asus rog x670'".replace("'", '"')) == ["eva-01"]
    # ``!=``: filled, with another value; empty fields are not "another value".
    assert await _names(alice, 'server.motherboard!="asus rog x670"') == ["eva-05"]
    # A url field reads as text.
    assert await _names(alice, "server.manual:asus.test") == ["eva-01"]
    # ``%`` and ``_`` are characters, not wildcards.
    assert await _names(alice, "server.motherboard:x_70") == []
    assert await _names(alice, "server.motherboard:%") == []

    message, at = await _invalid(alice, "server.motherboard>5")
    assert message == "Server.Motherboard is a text field: use : (has) or = (is), not >"
    assert at == "server.motherboard>5"


async def test_names_with_punctuation_are_written_with_underscores(api_database) -> None:
    alice = await member(api_database, "alice")
    rack = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Node.js box",
            "fields": [
                {"name": "Size (in)", "type": "number"},
                {"name": "Price/month", "type": "text"},
            ],
        },
    )
    f = {item["name"]: item["id"] for item in rack["fields"]}
    await alice.thing(
        "pi",
        class_ids=[rack["id"]],
        field_values=[
            {"field_id": f["Size (in)"], "value": "19"},
            {"field_id": f["Price/month"], "value": "cheap"},
        ],
    )
    await alice.thing("bare", class_ids=[rack["id"]])

    # Every run of spaces and punctuation is one ``_``; the dot in a class
    # name too, since a dot separates class from field.
    assert await _names(alice, "node_js_box.size_in>1") == ["pi"]
    assert await _names(alice, "node_js_box.size_in:*") == ["pi"]
    assert await _names(alice, "node_js_box.price_month:cheap") == ["pi"]
    assert await _names(alice, "!node_js_box.price_month") == ["bare"]
    assert await _names(alice, "class:node_js_box") == ["bare", "pi"]
    assert await _names(alice, 'class:"Node.js box"') == ["bare", "pi"]


async def test_one_quoted_phrase_is_a_name_as_typed(api_database) -> None:
    # What a picker sends for the text typed: the name, whatever it holds.
    alice = await member(api_database, "alice")
    for name in ('19" rack: top (A)\\', "R2:D2", "-5 freezer", "Box OR crate"):
        await alice.thing(name)

    assert await _names(alice, '"19\\" rack: top (A)\\\\"') == ['19" rack: top (A)\\']
    assert await _names(alice, '"R2:D2"') == ["R2:D2"]
    assert await _names(alice, '"-5 freezer"') == ["-5 freezer"]
    assert await _names(alice, '"Box OR crate"') == ["Box OR crate"]


async def test_empty_means_no_value_row_null_or_blank_and_filled_the_rest(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    assert await _names(alice, "!server.motherboard") == ["eva-02", "eva-03", "eva-04"]
    assert await _names(alice, "server.motherboard:*") == ["eva-01", "eva-05"]
    # Things without the class are neither empty nor filled ...
    assert await _names(alice, "class:server !server.motherboard") == [
        "eva-02",
        "eva-03",
        "eva-04",
    ]
    # ... and are what the negation of either adds.
    assert await _names(alice, "-!server.motherboard") == sorted(
        set(EVERYTHING) - {"eva-02", "eva-03", "eva-04"}
    )
    assert await _names(alice, "!gpu.vram") == ["Arc A380"]
    assert await _names(alice, "gpu.vram:*") == ["RTX 3060", "RTX 4090"]


async def test_numbers_compare_as_numbers(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    cases = {
        "gpu.vram>=12": ["RTX 3060", "RTX 4090"],
        "gpu.vram>12": ["RTX 4090"],
        "gpu.vram<24": ["RTX 3060"],
        "gpu.vram<=24": ["RTX 3060", "RTX 4090"],
        "gpu.vram=12": ["RTX 3060"],
        "gpu.vram:12": ["RTX 3060"],
        # Text order would put "100" before "24".
        "gpu.vram<100": ["RTX 3060", "RTX 4090"],
        "gpu.vram>=12.5": ["RTX 4090"],
        "gpu.vram>=12,5": ["RTX 4090"],
        "gpu.vram=12.000": ["RTX 3060"],
        # The field's unit may follow the number.
        "gpu.vram>=16GB": ["RTX 4090"],
        "gpu.vram>=16gb": ["RTX 4090"],
        # Filled and another number: Arc A380 has none.
        "gpu.vram!=12": ["RTX 4090"],
    }
    for query, names in cases.items():
        assert await _names(alice, query) == names, query

    message, at = await _invalid(alice, "x gpu.vram>=lots")
    assert message == "GPU.VRAM is a number field: compare it with a number"
    assert at == "lots"


async def test_slots_filled_empty_and_by_the_name_of_what_fills_them(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    assert await _names(alice, "server.gpu:*") == ["eva-01"]
    assert await _names(alice, "!server.gpu") == ["eva-02", "eva-03", "eva-04", "eva-05"]
    assert await _names(alice, "server.gpu:4090") == ["eva-01"]
    assert await _names(alice, "server.gpu:3060") == []
    assert await _names(alice, 'server.gpu="rtx 4090"') == ["eva-01"]
    message, at = await _invalid(alice, "server.gpu>=1")
    assert message.startswith("Server.GPU is a slot:") and at == "server.gpu>=1"


async def test_or_groups_and_negation(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    assert await _names(alice, "class:gpu OR maker:asus") == [
        "Arc A380",
        "Motherboard box",
        "RTX 3060",
        "RTX 4090",
    ]
    # OR binds tighter than the space: GPUs that are owned.
    assert await _names(alice, "class:gpu OR class:server status:wanted") == ["RTX 3060"]
    assert await _names(alice, "(class:gpu status:wanted) OR server.gpu:*") == [
        "RTX 3060",
        "eva-01",
    ]
    assert await _names(alice, "class:gpu -status:wanted") == ["Arc A380", "RTX 4090"]
    assert await _names(alice, "-(class:gpu OR class:server)") == ["Motherboard box"]
    assert await _names(alice, "status:owned|wanted class:gpu") == [
        "Arc A380",
        "RTX 3060",
        "RTX 4090",
    ]
    # A Thing with no maker is one without "asus" in it: NULL is no value, not "unknown".
    assert await _names(alice, "-maker:asus") == sorted(set(EVERYTHING) - {"Motherboard box"})
    assert await _names(alice, "-serial:*") == EVERYTHING


async def test_plain_words_match_names_makers_and_field_values(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    # A field's text, a field's number, a url's text.
    assert await _names(alice, "supermicro") == ["eva-05"]
    assert await _names(alice, "24") == ["RTX 4090"]
    assert await _names(alice, "asus.test") == ["eva-01"]
    # Name and maker as before.
    assert await _names(alice, "motherboard") == ["Motherboard box"]
    assert await _names(alice, "ASUS") == ["Motherboard box", "eva-01"]
    # Each word must match, each anywhere it can.
    assert await _names(alice, "asus rog") == ["eva-01"]
    assert await _names(alice, "asus box") == ["Motherboard box"]
    # A quoted phrase is one piece.
    assert await _names(alice, '"rog x670"') == ["eva-01"]
    assert await _names(alice, '"x670 rog"') == []
    assert await _names(alice, "boxes") == []
    assert await _names(alice, "tag:BOXES") == ["Motherboard box"]


async def test_keys_for_status_tag_place_and_name(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)
    rack = await alice.thing("Rack 2", is_place=True, parent_id=garage["id"])
    server = await alice.thing("eva-02", parent_id=rack["id"], tags=["Lab"])
    await alice.thing("SSD", parent_id=server["id"], status="gone")
    await alice.thing("Rack 2 rails", tags=["lab", "spares"])

    assert await _names(alice, "place:garage") == ["Rack 2", "SSD", "eva-02"]
    assert await _names(alice, 'place:"rack 2"') == ["SSD", "eva-02"]
    assert await _names(alice, "place=rack") == []
    assert await _names(alice, 'name:"rack 2"') == ["Rack 2", "Rack 2 rails"]
    assert await _names(alice, 'name="rack 2"') == ["Rack 2"]
    assert await _names(alice, "status:gone") == ["SSD"]
    assert await _names(alice, "tag:lab") == ["Rack 2 rails", "eva-02"]
    assert await _names(alice, "tag:lab -tag:spares") == ["eva-02"]
    assert await _names(alice, "!tag") == ["Garage", "Rack 2", "SSD"]
    assert await _names(alice, "tag:nothing-like-it") == []

    assert await _invalid(alice, "status:lost") == (
        'A status is owned, wanted, gone, not "lost"',
        "lost",
    )
    assert await _invalid(alice, "status:owned|") == ("Put a value on each side of |", "")


async def test_is_place_finds_places_and_minus_is_place_the_rest(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)
    shelf = await alice.thing("Shelf", is_place=True, parent_id=garage["id"])
    await alice.thing("Drill", parent_id=shelf["id"])
    await alice.thing("Lamp", status="wanted")

    assert await _names(alice, "is:place") == ["Garage", "Shelf"]
    assert await _names(alice, "IS=Place") == ["Garage", "Shelf"]
    assert await _names(alice, "-is:place") == ["Drill", "Lamp"]
    # What the Things page opens with.
    assert await _names(alice, "status:owned -is:place") == ["Drill"]
    assert await _invalid(alice, "is:box") == ('is: takes place or incomplete, not "box"', "box")


async def test_a_query_never_reaches_another_workspace(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await _homelab(alice, api_database)
    # Bob has a Server class of his own, and one alice does not have at all.
    bob_server = await bob.ok(
        "POST",
        "/api/classes",
        {"name": "Server", "fields": [{"name": "Motherboard", "type": "text"}]},
    )
    await bob.ok("POST", "/api/classes", {"name": "Secret", "fields": []})
    bob_place = await bob.thing("Bob garage", is_place=True)
    await bob.thing(
        "bob-01 asus",
        parent_id=bob_place["id"],
        class_ids=[bob_server["id"]],
        field_values=[{"field_id": bob_server["fields"][0]["id"], "value": "ASUS ROG"}],
        tags=["boxes"],
    )

    for query in [
        "asus",
        "rog",
        "server.motherboard:asus",
        "class:server",
        "!server.gpu",
        "tag:boxes",
        "place:garage",
        "-class:gpu",
        "-nothing-matches-this",
    ]:
        names = await _names(alice, query)
        assert not any(name.startswith("bob") for name in names), query
    assert await _names(bob, "class:server") == ["bob-01 asus"]
    assert await _names(bob, "!server.motherboard") == []
    # Another workspace's class is not a name here; nor are its fields.
    assert await _invalid(alice, "class:secret") == ('There is no class "secret"', "secret")
    assert await _invalid(bob, "server.gpu:*") == ('Server has no field "gpu"', "gpu")
    assert await _invalid(bob, "gpu.vram>1") == ('There is no class "gpu"', "gpu")


async def test_an_inch_mark_says_how_to_search_for_it(api_database) -> None:
    # A quote after a word is a quote never closed; what the message says to
    # write finds the Thing.
    alice = await member(api_database, "alice")
    await alice.thing('Seagate 3.5" HDD')
    await alice.thing("Seagate 3.5 tray")
    for typed in ('3.5"', 'name:3.5"'):
        message, at = await _invalid(alice, typed)
        assert at == '"'
        assert message.startswith('This quote is never closed. To search for a ", write \\" inside')
        assert await _names(alice, message.rsplit(": ", 1)[1]) == ['Seagate 3.5" HDD']


async def test_an_unreadable_query_answers_422_never_500(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    assert await _invalid(alice, 'name:"rack') == ("This quote is never closed", '"rack')
    assert await _invalid(alice, "(a OR b") == ("This ( is never closed", "(")
    assert await _invalid(alice, "foo:bar") == (
        (
            'There is no key "foo". A class field is class.field; to search for this text, '
            "put it in quotes"
        ),
        "foo",
    )
    assert await _invalid(alice, "server.cpu:*") == ('Server has no field "cpu"', "cpu")
    assert await _invalid(alice, "class>2") == ("class is compared with : or =, not >", "class>2")
    message, _at = await _invalid(alice, "a " * 300)
    assert message == "A query is at most 500 characters"
    message, _at = await _invalid(alice, "(" * 9 + "a" + ")" * 9)
    assert message == "Parentheses nest at most 8 deep"
    # A run of - is read, however long: an even one keeps, an odd one leaves out.
    servers = ["eva-01", "eva-02", "eva-03", "eva-04", "eva-05"]
    assert await _names(alice, "class:server " + "-" * 300 + "eva-01") == ["eva-01"]
    assert await _names(alice, "class:server " + "-" * 301 + "eva-01") == servers[1:]
    nested = "-(" * 8 + "-eva-01" + ")" * 8
    assert await _names(alice, "class:server " + nested) == servers[1:]

    # Text that looks like SQL, LIKE or the language itself is only ever a value.
    for query in [
        "'; DROP TABLE things; --",
        '"\\" OR 1=1 --"',
        "%",
        "_",
        "\\",
        "eva-0_",
        '"*"',
        "'",
        "name:%%",
        "server.motherboard:'",
        "gpu.vram>=1e400",
        "gpu.vram>=NaN",
        "😀 server.motherboard:😀",
    ]:
        status, body, _ = await alice.call("GET", "/api/things", q=query)
        assert status in (200, 422), (query, status, body)
    assert await _names(alice, "eva-0_") == []
    assert await _names(alice, "'; DROP TABLE things;") == []
    assert len(await _names(alice, "")) == len(EVERYTHING)


async def test_pages_of_a_query_follow_on(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    first = await alice.ok("GET", "/api/things", q="class:server", limit=2)
    second = await alice.ok(
        "GET", "/api/things", q="class:server", limit=2, cursor=first["next_cursor"]
    )
    third = await alice.ok(
        "GET", "/api/things", q="class:server", limit=2, cursor=second["next_cursor"]
    )
    names = [item["name"] for page in (first, second, third) for item in page["items"]]
    assert names == SERVERS and first["total"] == 5
    # A cursor is for the query it came from.
    status, _body, _ = await alice.call(
        "GET", "/api/things", q="class:gpu", limit=2, cursor=first["next_cursor"]
    )
    assert status == 400
