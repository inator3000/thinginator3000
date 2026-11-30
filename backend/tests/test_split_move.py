"""Moving some of a Thing's quantity: ``POST /things/{id}/move`` with ``quantity``.

A move of fewer than all of them splits the Thing: a new Thing of that many
goes where the move says, the rest stay, and the total stays what it was.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from inator_backend_kit import DiskSpaceGuard
from sqlalchemy import make_url

from app.infrastructure.file_store import DiskFileStore, get_file_store
from tests.databases import database_bundle
from tests.files_support import PDF, image_bytes
from tests.things_support import member

pytestmark = pytest.mark.asyncio


@pytest.fixture
def file_store(tmp_path: Path) -> Iterator[DiskFileStore]:
    from app.main import app

    store = DiskFileStore(tmp_path / "thing-files", DiskSpaceGuard(tmp_path, 0))
    app.dependency_overrides[get_file_store] = lambda: store
    try:
        yield store
    finally:
        app.dependency_overrides.pop(get_file_store, None)


async def _events(alice, thing_id: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing_id}/events"))["items"]


async def _batteries(alice) -> dict:
    """Garage > AA batteries ×5 (bought, priced per unit, tagged, a class value); Office."""

    cell = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Battery", "fields": [{"name": "Chemistry", "type": "text"}]},
    )
    garage = await alice.thing("Garage", is_place=True)
    office = await alice.thing("Office", is_place=True)
    batteries = await alice.thing(
        "AA batteries",
        parent_id=garage["id"],
        quantity=5,
        manufacturer="Eneloop",
        model="BK-3MCCE",
        serial_number="LOT-2291",
        purchased_at="2026-03-01",
        price="2.50",
        currency="EUR",
        vendor="Rozetka",
        notes="Charged in March",
        status="owned",
        tags=["Power", "Spares"],
        class_ids=[cell["id"]],
        field_values=[{"field_id": cell["fields"][0]["id"], "value": "NiMH"}],
    )
    return {"garage": garage, "office": office, "batteries": batteries, "cell": cell}


def _what_it_is(thing: dict) -> dict:
    """What a split copies: every field but where it is, how many and its ids."""

    return {
        key: value
        for key, value in thing.items()
        if key
        not in {
            "id",
            "asset_id",
            "asset_label",
            "parent_id",
            "path",
            "slot_field_id",
            "slot",
            "quantity",
            "created_at",
            "updated_at",
            "contents_value",
        }
    }


async def test_moving_some_of_them_splits_off_a_new_thing_and_keeps_the_total(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    lamp = await alice.thing("Lamp")  # holds the next asset id after the batteries

    moved = await alice.ok(
        "POST",
        f"/api/things/{source['id']}/move",
        {"parent_id": t["office"]["id"], "quantity": 2},
    )

    # The answer is the Thing now in the Office: a new one, of two.
    assert moved["id"] != source["id"]
    assert moved["parent_id"] == t["office"]["id"]
    assert moved["quantity"] == 2
    assert moved["asset_id"] == lamp["asset_id"] + 1
    rest = await alice.ok("GET", f"/api/things/{source['id']}")
    assert rest["parent_id"] == t["garage"]["id"]
    assert rest["quantity"] == 3
    assert rest["asset_id"] == source["asset_id"]
    # Everything it is travels with it: name, maker, purchase (price per
    # unit), notes, status, tags, classes and their values, the serial.
    new = await alice.ok("GET", f"/api/things/{moved['id']}")
    assert _what_it_is(new) == _what_it_is(rest)
    assert new["serial_number"] == "LOT-2291"
    assert new["price"] == rest["price"] == "2.50"
    # Five in all, as before, and so the value of the two places together.
    totals = []
    for place in ("garage", "office"):
        value = (await alice.ok("GET", f"/api/things/{t[place]['id']}"))["contents_value"]
        totals.append([(row["currency"], row["total"]) for row in value["total"]])
    assert totals == [[("EUR", "7.50")], [("EUR", "5.00")]]


async def test_a_split_reads_in_the_history_of_both_naming_the_other(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]

    moved = await alice.ok(
        "POST",
        f"/api/things/{source['id']}/move",
        {"parent_id": t["office"]["id"], "quantity": 3},
    )

    into = (await _events(alice, source["id"]))[0]
    assert into["event_type"] == "split_into"
    assert into["payload"]["count"] == 3
    assert into["payload"]["thing"]["id"] == moved["id"]
    assert into["payload"]["quantity"] == {"from": 5, "to": 2}
    assert into["payload"]["to"]["id"] == t["office"]["id"]
    assert set(into["linkable_thing_ids"]) == {moved["id"], t["office"]["id"]}

    history = await _events(alice, moved["id"])
    assert [event["event_type"] for event in history] == ["split_from"]
    came = history[0]
    assert came["payload"]["count"] == 3
    assert came["payload"]["thing"]["id"] == source["id"]
    assert came["payload"]["asset_id"] == moved["asset_id"]
    assert came["payload"]["parent"]["id"] == t["office"]["id"]
    assert set(came["linkable_thing_ids"]) == {source["id"], t["office"]["id"]}

    # A deleted other half is named, no longer linked.
    await alice.ok("DELETE", f"/api/things/{moved['id']}")
    assert (await _events(alice, source["id"]))[0]["linkable_thing_ids"] == [t["office"]["id"]]


async def test_some_of_them_split_off_where_they_already_are(api_database) -> None:
    # The Move dialog's "Split N here": the move names the place the Thing is
    # in, with fewer than all of them. A new Thing of that many stands beside
    # the rest, each with its own history naming the other.
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source, garage = t["batteries"], t["garage"]

    split = await alice.ok(
        "POST", f"/api/things/{source['id']}/move", {"parent_id": garage["id"], "quantity": 2}
    )

    assert split["id"] != source["id"]
    assert split["parent_id"] == garage["id"] and split["quantity"] == 2
    assert split["asset_id"] != source["asset_id"]
    rest = await alice.ok("GET", f"/api/things/{source['id']}")
    assert rest["parent_id"] == garage["id"] and rest["quantity"] == 3
    assert _what_it_is(await alice.ok("GET", f"/api/things/{split['id']}")) == _what_it_is(rest)
    garage_now = await alice.ok("GET", f"/api/things/{garage['id']}")
    assert garage_now["children_count"] == 2
    value = garage_now["contents_value"]["total"]
    assert [(row["currency"], row["total"]) for row in value] == [("EUR", "12.50")]

    into = (await _events(alice, source["id"]))[0]
    assert into["event_type"] == "split_into"
    assert into["payload"]["count"] == 2
    assert into["payload"]["quantity"] == {"from": 5, "to": 3}
    assert into["payload"]["to"]["id"] == garage["id"]
    assert set(into["linkable_thing_ids"]) == {split["id"], garage["id"]}
    history = await _events(alice, split["id"])
    assert [event["event_type"] for event in history] == ["split_from"]
    assert history[0]["payload"]["count"] == 2
    assert history[0]["payload"]["parent"]["id"] == garage["id"]
    assert set(history[0]["linkable_thing_ids"]) == {source["id"], garage["id"]}

    # Split again, here: one more Thing; the source keeps what is left.
    again = await alice.ok(
        "POST", f"/api/things/{source['id']}/move", {"parent_id": garage["id"], "quantity": 1}
    )
    assert again["id"] not in {source["id"], split["id"]} and again["quantity"] == 1
    assert (await alice.ok("GET", f"/api/things/{source['id']}"))["quantity"] == 2
    assert (await alice.ok("GET", f"/api/things/{garage['id']}"))["children_count"] == 3


async def test_some_of_them_split_off_at_the_top_level_where_they_are(api_database) -> None:
    alice = await member(api_database, "alice")
    cables = await alice.thing("USB-C cable", quantity=4)

    split = await alice.ok(
        "POST", f"/api/things/{cables['id']}/move", {"parent_id": None, "quantity": 1}
    )

    assert split["id"] != cables["id"]
    assert split["parent_id"] is None and split["quantity"] == 1
    assert (await alice.ok("GET", f"/api/things/{cables['id']}"))["quantity"] == 3
    into = (await _events(alice, cables["id"]))[0]
    assert into["event_type"] == "split_into" and into["payload"]["to"] is None


async def test_a_split_where_it_is_leaves_the_slot_with_the_source(api_database) -> None:
    # Fans filling a slot, split where they are without naming a slot: the
    # new Thing is loose inside the same parent, the rest still fill the slot.
    alice = await member(api_database, "alice")
    server_class, fan = await _server(alice)
    box = await alice.thing("eva-02", class_ids=[server_class["id"]])
    fans = await alice.thing("Noctua", parent_id=box["id"], slot_field_id=fan, quantity=3)

    split = await alice.ok(
        "POST", f"/api/things/{fans['id']}/move", {"parent_id": box["id"], "quantity": 1}
    )

    assert split["parent_id"] == box["id"] and split["slot_field_id"] is None
    rest = await alice.ok("GET", f"/api/things/{fans['id']}")
    assert rest["slot_field_id"] == fan and rest["quantity"] == 2


async def test_moving_more_than_there_are_where_they_are_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]

    status, body, _ = await alice.call(
        "POST",
        f"/api/things/{source['id']}/move",
        {"parent_id": t["garage"]["id"], "quantity": 6},
    )

    assert status == 409 and body["detail"]["code"] == "thing.move_quantity"
    assert (await alice.ok("GET", f"/api/things/{source['id']}"))["quantity"] == 5
    assert (await alice.ok("GET", f"/api/things/{t['garage']['id']}"))["children_count"] == 1


async def test_moving_all_of_them_is_the_plain_move(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    single = await alice.thing("Drill", parent_id=t["garage"]["id"])

    moved = await alice.ok(
        "POST",
        f"/api/things/{source['id']}/move",
        {"parent_id": t["office"]["id"], "quantity": 5},
    )
    assert moved["id"] == source["id"] and moved["quantity"] == 5
    assert moved["parent_id"] == t["office"]["id"]
    assert (await _events(alice, source["id"]))[0]["event_type"] == "moved"

    one = await alice.ok(
        "POST",
        f"/api/things/{single['id']}/move",
        {"parent_id": t["office"]["id"], "quantity": 1},
    )
    assert one["id"] == single["id"] and one["parent_id"] == t["office"]["id"]
    page = await alice.ok("GET", "/api/things", q="Drill")
    assert page["total"] == 1


@pytest.mark.parametrize("asked", [0, -1, 6, 50])
async def test_a_count_out_of_range_is_refused_and_nothing_changes(api_database, asked) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    before = await _events(alice, source["id"])

    status, body, _ = await alice.call(
        "POST",
        f"/api/things/{source['id']}/move",
        {"parent_id": t["office"]["id"], "quantity": asked},
    )

    if asked < 1:
        assert status == 422, body
    else:
        assert status == 409, body
        assert body["detail"]["code"] == "thing.move_quantity"
        assert body["detail"]["params"] == {"quantity": 5}
    rest = await alice.ok("GET", f"/api/things/{source['id']}")
    assert rest["quantity"] == 5 and rest["parent_id"] == t["garage"]["id"]
    assert await _events(alice, source["id"]) == before
    assert (await alice.ok("GET", f"/api/things/{t['office']['id']}"))["children_count"] == 0


async def test_a_second_split_counted_on_the_old_quantity_is_refused(api_database) -> None:
    # Two people both saw five and each moves three: the second asks for more
    # than are left, and is told how many there are now.
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    body = {"parent_id": t["office"]["id"], "quantity": 3}

    await alice.ok("POST", f"/api/things/{source['id']}/move", body)
    status, refused, _ = await alice.call("POST", f"/api/things/{source['id']}/move", body)

    assert status == 409 and refused["detail"]["code"] == "thing.move_quantity"
    assert refused["detail"]["params"] == {"quantity": 2}
    assert (await alice.ok("GET", f"/api/things/{source['id']}"))["quantity"] == 2


async def test_a_split_refuses_what_a_move_refuses(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    inside = await alice.thing("Pouch", parent_id=source["id"])

    for into in (source["id"], inside["id"]):
        status, body, _ = await alice.call(
            "POST", f"/api/things/{source['id']}/move", {"parent_id": into, "quantity": 2}
        )
        assert status == 409 and body["detail"]["code"] == "thing.move_cycle"
    assert (await alice.ok("GET", f"/api/things/{source['id']}"))["quantity"] == 5
    # What is inside it stays with the rest.
    moved = await alice.ok(
        "POST",
        f"/api/things/{source['id']}/move",
        {"parent_id": t["office"]["id"], "quantity": 2},
    )
    assert moved["children_count"] == 0
    assert (await alice.ok("GET", f"/api/things/{inside['id']}"))["parent_id"] == source["id"]


async def test_the_new_thing_has_copies_of_the_photos_and_documents(
    api_database, file_store
) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    base = f"/api/things/{source['id']}"
    red, blue = image_bytes("red"), image_bytes("blue")
    for data in (red, blue):
        status, _ = await alice.upload(f"{base}/photos", data, "p.png")
        assert status == 201
    status, _ = await alice.upload(f"{base}/documents", PDF, "manual.pdf", kind="manual")
    assert status == 201
    photos = (await alice.ok("GET", f"{base}/photos"))["items"]
    await alice.ok("POST", f"{base}/photos/{photos[1]['id']}/cover")
    photos = (await alice.ok("GET", f"{base}/photos"))["items"]

    moved = await alice.ok("POST", f"{base}/move", {"parent_id": t["office"]["id"], "quantity": 1})
    new_base = f"/api/things/{moved['id']}"
    copies = (await alice.ok("GET", f"{new_base}/photos"))["items"]
    # The same photos in the same order (cover first), files of its own.
    assert [(p["name"], p["size_bytes"], p["is_cover"]) for p in copies] == [
        (p["name"], p["size_bytes"], p["is_cover"]) for p in photos
    ]
    assert not {p["id"] for p in copies} & {p["id"] for p in photos}
    documents = (await alice.ok("GET", f"{new_base}/documents"))["items"]
    assert [(d["name"], d["kind"]) for d in documents] == [("manual.pdf", "manual")]

    # Deleting the rest leaves the split-off Thing's files whole.
    await alice.ok("DELETE", base)
    for photo, data in zip(copies, (blue, red), strict=True):
        status, _headers, body = await alice.download(f"{new_base}/photos/{photo['id']}/original")
        assert status == 200 and body == data
        status, _headers, _thumb = await alice.download(
            f"{new_base}/photos/{photo['id']}/thumbnail"
        )
        assert status == 200
    status, _headers, body = await alice.download(f"{new_base}/documents/{documents[0]['id']}/file")
    assert status == 200 and body == PDF


async def test_a_split_where_it_is_stores_files_of_its_own_never_a_hard_link(
    api_database, file_store
) -> None:
    # The runtime launcher refuses a store holding a hard-linked file.
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    base = f"/api/things/{t['batteries']['id']}"
    status, _ = await alice.upload(f"{base}/photos", image_bytes("red"), "p.png")
    assert status == 201
    status, _ = await alice.upload(f"{base}/documents", PDF, "manual.pdf", kind="manual")
    assert status == 201

    split = await alice.ok("POST", f"{base}/move", {"parent_id": t["garage"]["id"], "quantity": 1})

    new_base = f"/api/things/{split['id']}"
    assert len((await alice.ok("GET", f"{new_base}/photos"))["items"]) == 1
    assert len((await alice.ok("GET", f"{new_base}/documents"))["items"]) == 1
    stored = [path for path in file_store.root.rglob("*") if path.is_file()]
    assert stored
    assert [path for path in stored if path.stat().st_nlink != 1] == []


async def test_a_split_that_fails_leaves_no_copied_file_behind(api_database, file_store) -> None:
    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    base = f"/api/things/{source['id']}"
    await alice.upload(f"{base}/photos", image_bytes(), "p.png")
    stored = sorted(path for path in file_store.root.rglob("*") if path.is_file())

    status, body, _ = await alice.call(
        "POST", f"{base}/move", {"parent_id": source["id"], "quantity": 1}
    )

    assert status == 409 and body["detail"]["code"] == "thing.move_cycle"
    assert sorted(path for path in file_store.root.rglob("*") if path.is_file()) == stored


async def test_a_split_whose_commit_fails_removes_the_copies_it_stored(
    api_database, file_store, monkeypatch
) -> None:
    # The copies are stored just before the COMMIT; one that fails (known not
    # to have committed) takes them away again and leaves the Thing whole.
    from app.transport.http import things as things_routes

    alice = await member(api_database, "alice")
    t = await _batteries(alice)
    source = t["batteries"]
    base = f"/api/things/{source['id']}"
    await alice.upload(f"{base}/photos", image_bytes(), "p.png")
    await alice.upload(f"{base}/documents", PDF, "manual.pdf")
    stored = sorted(path for path in file_store.root.rglob("*") if path.is_file())
    real_factory = things_routes.mutation_uow_factory

    class FailingCommit(Exception):
        pass

    def failing_factory(db):
        factory = real_factory(db)

        def make():
            uow = factory()

            async def commit():
                raise FailingCommit

            uow.commit = commit
            return uow

        return make

    monkeypatch.setattr(things_routes, "mutation_uow_factory", failing_factory)
    with pytest.raises(FailingCommit):
        await alice.call("POST", f"{base}/move", {"parent_id": t["office"]["id"], "quantity": 2})
    monkeypatch.undo()

    assert sorted(path for path in file_store.root.rglob("*") if path.is_file()) == stored
    rest = await alice.ok("GET", base)
    assert rest["quantity"] == 5 and rest["photos_count"] == 1
    assert (await alice.ok("GET", f"/api/things/{t['office']['id']}"))["children_count"] == 0


async def _server(alice) -> tuple[dict, str]:
    server = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Server", "fields": [{"name": "Fan", "type": "item", "max": 2}]},
    )
    return server, server["fields"][0]["id"]


async def test_filling_a_slot_from_a_stack_takes_one(api_database) -> None:
    alice = await member(api_database, "alice")
    server_class, fan = await _server(alice)
    box = await alice.thing("eva-02", class_ids=[server_class["id"]])
    shelf = await alice.thing("Shelf", is_place=True)
    fans = await alice.thing("Noctua NF-A12", parent_id=shelf["id"], quantity=4)

    installed = await alice.ok(
        "POST",
        f"/api/things/{fans['id']}/move",
        {"parent_id": box["id"], "slot_field_id": fan, "quantity": 1},
    )

    assert installed["id"] != fans["id"] and installed["quantity"] == 1
    assert installed["parent_id"] == box["id"] and installed["slot_field_id"] == fan
    rest = await alice.ok("GET", f"/api/things/{fans['id']}")
    assert rest["quantity"] == 3 and rest["parent_id"] == shelf["id"]
    assert rest["slot_field_id"] is None
    filled = (await _events(alice, box["id"]))[0]
    assert filled["event_type"] == "slot_filled"
    assert filled["payload"]["child"]["id"] == installed["id"]
    came = (await _events(alice, installed["id"]))[0]
    assert came["payload"]["slot"]["id"] == fan

    # A second one from the same stack, and then the slot is full.
    await alice.ok(
        "POST",
        f"/api/things/{fans['id']}/move",
        {"parent_id": box["id"], "slot_field_id": fan, "quantity": 1},
    )
    status, body, _ = await alice.call(
        "POST",
        f"/api/things/{fans['id']}/move",
        {"parent_id": box["id"], "slot_field_id": fan, "quantity": 1},
    )
    assert status == 409 and body["detail"]["code"] == "thing.slot_full"
    assert (await alice.ok("GET", f"/api/things/{fans['id']}"))["quantity"] == 2


async def test_a_stack_already_inside_fills_the_slot_with_one_and_stays_loose(
    api_database,
) -> None:
    # The Fill picker's "Already inside": the same parent, only a slot named.
    alice = await member(api_database, "alice")
    server_class, fan = await _server(alice)
    box = await alice.thing("eva-02", class_ids=[server_class["id"]])
    fans = await alice.thing("Noctua NF-A12", parent_id=box["id"], quantity=3)

    installed = await alice.ok(
        "POST",
        f"/api/things/{fans['id']}/move",
        {"parent_id": box["id"], "slot_field_id": fan, "quantity": 1},
    )

    assert installed["id"] != fans["id"] and installed["slot_field_id"] == fan
    rest = await alice.ok("GET", f"/api/things/{fans['id']}")
    assert rest["quantity"] == 2 and rest["parent_id"] == box["id"]
    assert rest["slot_field_id"] is None
    box_now = await alice.ok("GET", f"/api/things/{box['id']}")
    assert box_now["children_count"] == 2


async def test_a_split_into_the_slot_its_source_fills_needs_room_for_the_new_thing(
    api_database,
) -> None:
    # The source counts in the slot already; the Thing split off is one more.
    alice = await member(api_database, "alice")
    server = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Server", "fields": [{"name": "Fan", "type": "item", "max": 1}]},
    )
    fan = server["fields"][0]["id"]
    box = await alice.thing("eva-02", class_ids=[server["id"]])
    fans = await alice.thing("Noctua", parent_id=box["id"], slot_field_id=fan, quantity=3)

    status, body, _ = await alice.call(
        "POST",
        f"/api/things/{fans['id']}/move",
        {"parent_id": box["id"], "slot_field_id": fan, "quantity": 1},
    )

    assert status == 409 and body["detail"]["code"] == "thing.slot_full"
    assert (await alice.ok("GET", f"/api/things/{fans['id']}"))["quantity"] == 3


async def test_another_workspace_cannot_split_or_receive_a_split(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    t = await _batteries(alice)
    bobs = await bob.thing("Bob's shelf", is_place=True)

    status, _body, _ = await bob.call(
        "POST",
        f"/api/things/{t['batteries']['id']}/move",
        {"parent_id": bobs["id"], "quantity": 2},
    )
    assert status == 404
    status, body, _ = await alice.call(
        "POST",
        f"/api/things/{t['batteries']['id']}/move",
        {"parent_id": bobs["id"], "quantity": 2},
    )
    assert status == 404 and body["detail"]["code"] == "thing.parent_not_found"
    assert (await alice.ok("GET", f"/api/things/{t['batteries']['id']}"))["quantity"] == 5


async def test_two_splits_at_once_never_move_more_than_there_are(
    postgres_schema_database: str,
) -> None:
    # Both saw five and each moves three, at the same moment: one lands, the
    # other is refused against the quantity the first one left. Never two new
    # Things of three and a source of minus one, never a lost update.
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        office = await alice.thing("Office", is_place=True)
        for round_number in range(8):
            stack = await alice.thing(f"Cells {round_number}", quantity=5)
            body = {"parent_id": office["id"], "quantity": 3}
            answers = await asyncio.gather(
                alice.call("POST", f"/api/things/{stack['id']}/move", body),
                alice.call("POST", f"/api/things/{stack['id']}/move", body),
            )
            statuses = sorted(status for status, _body, _cookies in answers)
            assert statuses == [200, 409], answers
            refused = next(body for status, body, _ in answers if status == 409)
            assert refused["detail"]["code"] == "thing.move_quantity"
            assert (await alice.ok("GET", f"/api/things/{stack['id']}"))["quantity"] == 2
            page = await alice.ok("GET", "/api/things", q=f'"Cells {round_number}"')
            assert sorted(item["quantity"] for item in page["items"]) == [2, 3]
