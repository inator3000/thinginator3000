"""Reservations on a static list's public link: a visitor reserves some of a
wanted Thing, and others see it is taken; only the visitor's key takes it
back; the list's members see who (``shown``) or how many (``surprise``) and
remove them. A list takes none until someone turns them on, a dynamic one
never does, and a code that matches nothing tells nothing more."""

from __future__ import annotations

import io
import json
import secrets
import zipfile
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app import config
from db.models import ListReservation, ThingList
from tests.app_http import app_request_raw
from tests.export_support import fetch_export
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def new_key() -> str:
    return "".join(secrets.choice(CROCKFORD) for _ in range(10))


def _token(path: str) -> str:
    return path.removeprefix("/l/")


async def _visit(
    method: str,
    path: str,
    *,
    key: str | None = None,
    payload: dict | None = None,
    host: str | None = None,
) -> tuple[int, dict, dict[str, str]]:
    headers = {"x-visitor-key": key} if key is not None else {}
    status, raw_headers, body = await app_request_raw(
        method,
        path,
        body=json.dumps(payload).encode() if payload is not None else None,
        content_type="application/json" if payload is not None else None,
        headers=headers,
        client_host=host or f"anon-{uuid4().hex[:8]}",
    )
    return status, json.loads(body) if body else {}, {k.lower(): v for k, v in raw_headers}


async def _page(token: str, key: str | None = None, host: str | None = None) -> dict:
    status, page, _ = await _visit("GET", f"/api/public/lists/{token}", key=key, host=host)
    assert status == 200, page
    return page


def _by_name(page: dict) -> dict[str, dict]:
    return {thing["name"]: thing for thing in page["things"]}


async def _reserve(token: str, ref: str, key: str, count: int = 1, name: str | None = None):
    payload = {"count": count} | ({"name": name} if name is not None else {})
    return await _visit(
        "PUT", f"/api/public/lists/{token}/reservations/{ref}", key=key, payload=payload
    )


async def _unreserve(token: str, ref: str, key: str):
    return await _visit("DELETE", f"/api/public/lists/{token}/reservations/{ref}", key=key)


async def _restore(token: str, key: str | None, host: str | None = None):
    return await _visit("POST", f"/api/public/lists/{token}/restore", key=key, host=host)


async def _wishlist(alice, mode: str = "shown"):
    """A static wishlist taking reservations: a drill (one wanted), lamps
    (four) and a Thing already owned; and its link's token."""

    drill = await alice.thing("Drill", status="wanted")
    lamp = await alice.thing("Lamp", status="wanted", quantity=4)
    kettle = await alice.thing("Kettle", status="owned")
    wishlist = await alice.ok("POST", "/api/lists", {"name": "Birthday", "kind": "static"})
    for thing in (drill, lamp, kettle):
        await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": thing["id"]})
    changed = await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"reservations": mode})
    assert changed["reservations"] == mode
    share = await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share")
    return wishlist, _token(share["path"]), {"drill": drill, "lamp": lamp, "kettle": kettle}


async def test_a_reservation_shows_on_the_link_and_only_its_key_takes_it_back(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    _wishlist_row, token, things = await _wishlist(alice)
    anna, bob = new_key(), new_key()

    page = await _page(token)
    assert page["reservations"] == "shown"
    lamp = _by_name(page)["Lamp"]
    assert (lamp["reservable"], lamp["wanted"], lamp["reserved"], lamp["mine"]) == (
        True,
        4,
        0,
        None,
    )
    assert things["lamp"]["id"] not in json.dumps(page), "a ref names no id"

    status, state, _ = await _reserve(token, lamp["ref"], anna, 2, name="Anna")
    assert status == 200, state
    assert (state["reserved"], state["mine"], state["wanted"]) == (2, 2, 4)

    mine = _by_name(await _page(token, anna))["Lamp"]
    assert (mine["reserved"], mine["mine"]) == (2, 2)
    stranger = _by_name(await _page(token, bob))["Lamp"]
    assert (stranger["reserved"], stranger["mine"]) == (2, 0)
    assert "Anna" not in json.dumps(await _page(token, anna)), "names are never public"

    # A second PUT replaces the key's own count, it does not add to it.
    status, state, _ = await _reserve(token, lamp["ref"], anna, 3)
    assert (status, state["reserved"], state["mine"]) == (200, 3, 3)

    status, _, _ = await _unreserve(token, lamp["ref"], bob)
    assert status == 204
    assert _by_name(await _page(token))["Lamp"]["reserved"] == 3, "another key's stays"

    status, _, _ = await _unreserve(token, lamp["ref"], anna)
    assert status == 204
    assert _by_name(await _page(token, anna))["Lamp"]["reserved"] == 0
    status, _, _ = await _unreserve(token, lamp["ref"], anna)
    assert status == 204, "un-reserving twice is no error"

    status, body, _ = await _reserve(token, lamp["ref"], "not-a-key")
    assert (status, body["detail"]["code"]) == (404, "list_share.not_found")
    status, body, _ = await _reserve(token, "x" * 22, anna)
    assert (status, body["detail"]["code"]) == (404, "list_share.not_found")


async def test_more_than_is_wanted_is_never_reserved(api_database) -> None:
    alice = await member(api_database, "alice")
    _wishlist_row, token, _things = await _wishlist(alice)
    lamp = _by_name(await _page(token))["Lamp"]
    anna, bob = new_key(), new_key()

    status, body, _ = await _reserve(token, lamp["ref"], anna, 5)
    assert (status, body["detail"]["code"]) == (409, "reservation.full")
    assert (await _reserve(token, lamp["ref"], anna, 3))[0] == 200
    status, body, _ = await _reserve(token, lamp["ref"], bob, 2)
    assert (status, body["detail"]["code"]) == (409, "reservation.full")
    assert body["detail"]["params"] == {"left": 1}
    status, state, _ = await _reserve(token, lamp["ref"], bob, 1)
    assert (status, state["reserved"]) == (200, 4)


async def test_a_visitor_takes_fewer_after_the_owner_wants_fewer(api_database) -> None:
    alice = await member(api_database, "alice")
    _wishlist_row, token, things = await _wishlist(alice)
    lamp = _by_name(await _page(token))["Lamp"]
    anna, bob = new_key(), new_key()
    assert (await _reserve(token, lamp["ref"], anna, 3))[0] == 200
    assert (await _reserve(token, lamp["ref"], bob, 1))[0] == 200
    await alice.ok("PATCH", f"/api/things/{things['lamp']['id']}", {"quantity": 1})

    status, state, _ = await _reserve(token, lamp["ref"], anna, 2)
    assert (status, state.get("mine")) == (200, 2), state
    # Never more than they hold while others and they are past what is wanted.
    status, body, _ = await _reserve(token, lamp["ref"], anna, 3)
    assert (status, body["detail"]["code"]) == (409, "reservation.full")
    assert _by_name(await _page(token, anna))["Lamp"]["mine"] == 2


async def test_one_key_reserves_at_most_so_many_things_of_a_list(api_database, monkeypatch) -> None:
    from app import config

    monkeypatch.setattr(config, "THING_PUBLIC_RESERVE_MAX_PER_VISITOR", 1)
    alice = await member(api_database, "alice")
    _wishlist_row, token, _things = await _wishlist(alice)
    page = _by_name(await _page(token))
    anna = new_key()

    assert (await _reserve(token, page["Drill"]["ref"], anna))[0] == 200
    status, body, _ = await _reserve(token, page["Lamp"]["ref"], anna)
    assert (status, body["detail"]["code"]) == (409, "reservation.limit")
    assert (await _reserve(token, page["Drill"]["ref"], anna))[0] == 200, "its own one changes"
    assert (await _reserve(token, page["Lamp"]["ref"], new_key()))[0] == 200


async def test_only_wanted_things_of_a_static_list_that_takes_them_are_reserved(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    wishlist, token, _things = await _wishlist(alice)
    page = _by_name(await _page(token))
    kettle = page["Kettle"]
    assert kettle["reservable"] is False, "an owned Thing is not reservable"
    status, body, _ = await _reserve(token, kettle["ref"], new_key())
    assert (status, body["detail"]["code"]) == (409, "reservation.not_reservable")

    saved = await alice.ok("POST", "/api/lists", {"name": "Wanted", "status": "wanted"})
    status, body, _ = await alice.call(
        "PATCH", f"/api/lists/{saved['id']}", {"reservations": "shown"}
    )
    assert (status, body["detail"]["code"]) == (422, "list.reservations_static")
    assert (await alice.ok("GET", f"/api/lists/{saved['id']}"))["reservations"] == "off"
    async with api_database.session_factory() as db:
        with pytest.raises(IntegrityError):
            await db.execute(
                update(ThingList)
                .where(ThingList.id == UUID(saved["id"]))
                .values(reservations="shown")
            )
            await db.commit()

    drill_ref = page["Drill"]["ref"]
    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"reservations": "off"})
    off = await _page(token)
    assert (off["reservations"], off["visitor_scope"]) == ("off", None)
    assert {(t["ref"], t["reservable"], t["reserved"]) for t in off["things"]} == {
        (None, False, None)
    }
    status, body, _ = await _reserve(token, drill_ref, new_key())
    assert (status, body["detail"]["code"]) == (409, "reservation.not_reservable")


async def test_owner_changes_keep_reservations(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, token, things = await _wishlist(alice)
    lamp = _by_name(await _page(token))["Lamp"]
    anna = new_key()
    assert (await _reserve(token, lamp["ref"], anna, 3, name="Anna"))[0] == 200

    # Fewer wanted than reserved: nothing is deleted, the lamp reads as all reserved.
    await alice.ok("PATCH", f"/api/things/{things['lamp']['id']}", {"quantity": 2})
    lamp = _by_name(await _page(token, anna))["Lamp"]
    assert (lamp["wanted"], lamp["reserved"], lamp["mine"]) == (2, 2, 3)
    held = await alice.ok("GET", f"/api/lists/{wishlist['id']}/reservations")
    assert (held["total"], [row["count"] for row in held["items"]]) == (3, [3])

    # Bought: no longer reservable, and its reservations stay.
    await alice.ok("PATCH", f"/api/things/{things['lamp']['id']}", {"status": "owned"})
    lamp = _by_name(await _page(token))["Lamp"]
    assert lamp["reservable"] is False
    status, body, _ = await _reserve(token, lamp["ref"], anna, 1)
    assert (status, body["detail"]["code"]) == (409, "reservation.not_reservable")
    assert (await alice.ok("GET", f"/api/lists/{wishlist['id']}/reservations"))["total"] == 3


async def test_a_link_turned_off_or_replaced_keeps_its_reservations_and_keys(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    wishlist, token, _things = await _wishlist(alice)
    old = _by_name(await _page(token))["Drill"]
    anna = new_key()
    assert (await _reserve(token, old["ref"], anna, name="Anna"))[0] == 200
    scope = (await _page(token))["visitor_scope"]

    share = await alice.ok("POST", f"/api/lists/{wishlist['id']}/share/regenerate")
    new_token = _token(share["path"])
    assert (await _visit("GET", f"/api/public/lists/{token}"))[0] == 404
    status, body, _ = await _reserve(new_token, old["ref"], anna)
    assert (status, body["detail"]["code"]) == (404, "list_share.not_found"), "a ref is per link"
    page = await _page(new_token, anna)
    assert page["visitor_scope"] == scope, "the key's list is the same list"
    drill = _by_name(page)["Drill"]
    assert drill["ref"] != old["ref"]
    assert (drill["reserved"], drill["mine"]) == (1, 1)
    assert (await _unreserve(new_token, drill["ref"], anna))[0] == 204
    assert _by_name(await _page(new_token))["Drill"]["reserved"] == 0

    assert (await _reserve(new_token, drill["ref"], anna, name="Anna"))[0] == 200
    await alice.ok("DELETE", f"/api/lists/{wishlist['id']}/share")
    for method in ("GET", "PUT", "DELETE"):
        path = f"/api/public/lists/{new_token}"
        if method != "GET":
            path += f"/reservations/{drill['ref']}"
        payload = {"count": 1} if method == "PUT" else None
        status, body, _ = await _visit(method, path, key=anna, payload=payload)
        assert (status, body["detail"]["code"]) == (404, "list_share.not_found"), method
    held = await alice.ok("GET", f"/api/lists/{wishlist['id']}/reservations")
    assert [(row["name"], row["count"]) for row in held["items"]] == [("Anna", 1)]


async def test_members_see_who_reserved_in_shown_mode_and_only_how_many_in_surprise(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    wishlist, token, things = await _wishlist(alice)
    page = _by_name(await _page(token))
    assert (await _reserve(token, page["Lamp"]["ref"], new_key(), 2, name="Anna"))[0] == 200
    assert (await _reserve(token, page["Drill"]["ref"], new_key()))[0] == 200
    viewer = await _joined(api_database, alice, "vera", "viewer")

    status, held = await viewer("GET", f"/api/lists/{wishlist['id']}/reservations")
    assert status == 200
    assert held["reservations"] == "shown"
    assert held["total"] == 3
    assert sorted((row["thing_id"], row["name"], row["count"]) for row in held["items"]) == sorted(
        [(things["lamp"]["id"], "Anna", 2), (things["drill"]["id"], None, 1)]
    )

    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"reservations": "surprise"})
    for who in (viewer, alice):
        status, held, *_ = await (who.call if who is alice else who)(
            "GET", f"/api/lists/{wishlist['id']}/reservations"
        )
        assert (status, held) == (200, {"reservations": "surprise", "total": 3, "items": None})
    assert _by_name(await _page(token))["Lamp"]["reserved"] == 2, "the link still shows them"

    status, body = await viewer("DELETE", f"/api/lists/{wishlist['id']}/reservations")
    assert status == 403, body
    assert (await alice.ok("GET", f"/api/lists/{wishlist['id']}/reservations"))["total"] == 3
    status, _, _ = await alice.call("DELETE", f"/api/lists/{wishlist['id']}/reservations")
    assert status == 204
    assert (await alice.ok("GET", f"/api/lists/{wishlist['id']}/reservations"))["total"] == 0
    assert _by_name(await _page(token))["Lamp"]["reserved"] == 0


async def test_a_member_removes_one_reservation_of_their_own_list_only(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, token, _things = await _wishlist(alice)
    page = _by_name(await _page(token))
    anna = new_key()
    assert (await _reserve(token, page["Lamp"]["ref"], anna, name="Anna"))[0] == 200
    assert (await _reserve(token, page["Drill"]["ref"], new_key()))[0] == 200
    held = await alice.ok("GET", f"/api/lists/{wishlist['id']}/reservations")
    annas = next(row for row in held["items"] if row["name"] == "Anna")

    bob = await member(api_database, "bob")
    other, _other_token, _ = await _wishlist(bob)
    status, body, _ = await bob.call(
        "DELETE", f"/api/lists/{other['id']}/reservations/{annas['id']}"
    )
    assert (status, body["detail"]["code"]) == (404, "reservation.not_found")
    second = await alice.ok("POST", "/api/lists", {"name": "Second", "kind": "static"})
    status, body, _ = await alice.call(
        "DELETE", f"/api/lists/{second['id']}/reservations/{annas['id']}"
    )
    assert (status, body["detail"]["code"]) == (404, "reservation.not_found"), "another list's"
    viewer = await _joined(api_database, alice, "vera", "viewer")
    status, _ = await viewer("DELETE", f"/api/lists/{wishlist['id']}/reservations/{annas['id']}")
    assert status == 403

    status, _, _ = await alice.call(
        "DELETE", f"/api/lists/{wishlist['id']}/reservations/{annas['id']}"
    )
    assert status == 204
    after = _by_name(await _page(token, anna))
    assert (after["Lamp"]["reserved"], after["Lamp"]["mine"]) == (0, 0)
    assert after["Drill"]["reserved"] == 1


async def test_reservations_go_with_their_item_and_their_thing(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, token, things = await _wishlist(alice)
    page = _by_name(await _page(token))
    assert (await _reserve(token, page["Lamp"]["ref"], new_key()))[0] == 200
    assert (await _reserve(token, page["Drill"]["ref"], new_key()))[0] == 200

    await alice.ok("DELETE", f"/api/lists/{wishlist['id']}/items/{things['lamp']['id']}")
    status, _, _ = await alice.call("DELETE", f"/api/things/{things['drill']['id']}")
    assert status in (200, 204)
    async with api_database.session_factory() as db:
        left = (await db.execute(select(func.count()).select_from(ListReservation))).scalar_one()
    assert left == 0


async def test_the_database_holds_no_key_and_no_visitor_across_lists(api_database) -> None:
    alice = await member(api_database, "alice")
    _first, token, _ = await _wishlist(alice)
    second = await alice.ok("POST", "/api/lists", {"name": "Second", "kind": "static"})
    gift = await alice.thing("Gift", status="wanted")
    await alice.ok("POST", f"/api/lists/{second['id']}/items", {"thing_id": gift["id"]})
    await alice.ok("PATCH", f"/api/lists/{second['id']}", {"reservations": "shown"})
    second_token = _token((await alice.ok("PUT", f"/api/lists/{second['id']}/share"))["path"])
    anna = new_key()
    assert (await _reserve(token, _by_name(await _page(token))["Drill"]["ref"], anna))[0] == 200
    gift_ref = _by_name(await _page(second_token))["Gift"]["ref"]
    assert (await _reserve(second_token, gift_ref, anna))[0] == 200

    async with api_database.session_factory() as db:
        hashes = list((await db.execute(select(ListReservation.holder_hash))).scalars())
    assert len(set(hashes)) == 2, "one key, a different hash on each list"
    assert all(anna not in value for value in hashes)


async def test_a_recovery_code_restores_the_page_of_its_list_only(api_database) -> None:
    alice = await member(api_database, "alice")
    _wishlist_row, token, _ = await _wishlist(alice)
    anna = new_key()
    assert (await _reserve(token, _by_name(await _page(token))["Lamp"]["ref"], anna, 2))[0] == 200

    status, page, headers = await _restore(token, anna)
    assert status == 200, page
    assert _by_name(page)["Lamp"]["mine"] == 2
    assert headers["cache-control"] == "no-store"

    for wrong in (new_key(), "bad", None):
        status, body, _ = await _restore(token, wrong)
        assert (status, body["detail"]["code"]) == (404, "reservation.code_unknown"), wrong
        assert body["detail"]["message"] == "No reservations for this code"

    bob = await member(api_database, "bob")
    _other, other_token, _ = await _wishlist(bob)
    status, body, _ = await _restore(other_token, anna)
    assert (status, body["detail"]["code"]) == (404, "reservation.code_unknown")


async def test_codes_that_match_nothing_lock_only_the_client_that_sent_them(
    api_database, monkeypatch
) -> None:
    from app.transport.http.public_lists import code_limits

    monkeypatch.setattr(code_limits.per_client, "limit", 3)
    alice = await member(api_database, "alice")
    _wishlist_row, token, _ = await _wishlist(alice)
    anna = new_key()
    assert (await _reserve(token, _by_name(await _page(token))["Lamp"]["ref"], anna))[0] == 200
    guesser = f"guesser-{uuid4().hex[:8]}"

    # Reading the list with a key that holds nothing counts too: no way round.
    assert _by_name(await _page(token, new_key(), host=guesser))["Lamp"]["mine"] == 0
    for _ in range(2):
        assert (await _restore(token, new_key(), host=guesser))[0] == 404
    status, body, headers = await _restore(token, anna, host=guesser)
    assert (status, body["detail"]["code"]) == (429, "reservation.codes_locked"), "right or wrong"
    assert int(headers["retry-after"]) >= 1
    assert headers["x-robots-tag"] == "noindex, nofollow"
    assert _by_name(await _page(token, anna, host=guesser))["Lamp"]["mine"] is None

    # Everyone else reads and restores as before.
    assert _by_name(await _page(token, anna))["Lamp"]["mine"] == 1
    assert (await _restore(token, anna))[0] == 200


async def test_codes_restored_from_many_clients_lock_the_lists_restores_only(
    api_database, monkeypatch
) -> None:
    from app.transport.http.public_lists import code_limits

    monkeypatch.setattr(code_limits.per_list, "limit", 2)
    alice = await member(api_database, "alice")
    _wishlist_row, token, _ = await _wishlist(alice)
    anna = new_key()
    assert (await _reserve(token, _by_name(await _page(token))["Lamp"]["ref"], anna))[0] == 200

    # Reads with keys that hold nothing, from anyone, never lock the list.
    for _ in range(3):
        assert _by_name(await _page(token, new_key()))["Lamp"]["mine"] == 0
    assert (await _restore(token, anna))[0] == 200

    for _ in range(2):
        assert (await _restore(token, new_key()))[0] == 404
    status, body, _ = await _restore(token, anna)
    assert (status, body["detail"]["code"]) == (429, "reservation.codes_locked")
    assert _by_name(await _page(token, anna))["Lamp"]["mine"] == 1, "reading is never blinded"

    bob = await member(api_database, "bob")
    _other, other_token, _ = await _wishlist(bob)
    assert (await _restore(other_token, new_key()))[0] == 404, "another list takes codes"


async def test_reserving_is_rate_limited_per_client_with_the_links_headers(
    api_database, monkeypatch
) -> None:
    from app.transport.http.public_lists import public_reserve_rate_limit

    monkeypatch.setattr(public_reserve_rate_limit, "_limit", 2, raising=True)
    alice = await member(api_database, "alice")
    _wishlist_row, token, _ = await _wishlist(alice)
    lamp = _by_name(await _page(token))["Lamp"]
    host = f"visitor-{uuid4().hex[:8]}"
    key = new_key()

    for method in ("PUT", "DELETE"):
        status, _, _ = await _visit(
            method,
            f"/api/public/lists/{token}/reservations/{lamp['ref']}",
            key=key,
            payload={"count": 1} if method == "PUT" else None,
            host=host,
        )
        assert status in (200, 204)
    status, _, headers = await _restore(token, key, host=host)
    assert status == 429, "restoring shares the limit"
    assert headers["cache-control"] == "no-store"
    assert headers["x-robots-tag"] == "noindex, nofollow"
    assert headers["referrer-policy"] == "no-referrer"
    assert (await _visit("GET", f"/api/public/lists/{token}", host=host))[0] == 200


async def test_an_export_leaves_reservations_out(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    _wishlist_row, token, _ = await _wishlist(alice)
    lamp = _by_name(await _page(token))["Lamp"]
    assert (await _reserve(token, lamp["ref"], new_key(), name="Annabelle"))[0] == 200

    export = await fetch_export(alice)
    with zipfile.ZipFile(io.BytesIO(export.raw)) as archive:
        text = "".join(
            archive.read(name).decode("utf-8", "replace")
            for name in archive.namelist()
            if name.endswith(".json")
        )
    assert "Birthday" in text
    assert "Annabelle" not in text
    assert "reserv" not in text


@pytest.mark.parametrize("api_database_url", ["postgresql"], indirect=True)
async def test_two_visitors_racing_for_the_last_one_get_one_each_answer(api_database) -> None:
    import asyncio

    alice = await member(api_database, "alice")
    wishlist, token, _ = await _wishlist(alice)
    for round_number in range(8):
        gift = await alice.thing(f"Gift {round_number}", status="wanted")
        await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": gift["id"]})
        ref = _by_name(await _page(token))[f"Gift {round_number}"]["ref"]
        answers = await asyncio.gather(
            _reserve(token, ref, new_key()), _reserve(token, ref, new_key())
        )
        assert sorted(status for status, _, _ in answers) == [200, 409], answers
        assert _by_name(await _page(token))[f"Gift {round_number}"]["reserved"] == 1


async def test_a_visitor_key_is_ten_crockford_characters() -> None:
    from app.application.lists import reservations

    assert reservations.valid_key("0123456789")
    assert reservations.valid_key("ABCDEFGHJK")
    for bad in ("ABCD-EFGH-JK", "abcdefghjk", "ABCDEFGHIK", "ABCDEFGHJ", "ABCDEFGHJKM", None):
        assert not reservations.valid_key(bad), bad


async def test_a_surprise_keeps_no_name_even_once_the_owner_asks_to_see(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, token, things = await _wishlist(alice)
    page = _by_name(await _page(token))
    anna, boris = new_key(), new_key()
    assert (await _reserve(token, page["Lamp"]["ref"], anna, name="Anna"))[0] == 200
    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"reservations": "surprise"})
    # A name sent all the same is dropped, and one given while the owner saw
    # who reserves goes once its reservation is made anew under the surprise.
    assert (await _reserve(token, page["Drill"]["ref"], boris, name="Boris"))[0] == 200
    assert (await _reserve(token, page["Lamp"]["ref"], anna, 2, name="Anna"))[0] == 200

    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"reservations": "shown"})
    held = await alice.ok("GET", f"/api/lists/{wishlist['id']}/reservations")
    assert sorted((row["thing_id"], row["name"], row["count"]) for row in held["items"]) == sorted(
        [(things["lamp"]["id"], None, 2), (things["drill"]["id"], None, 1)]
    )


async def test_a_locked_visitor_s_code_works_again_a_minute_later(
    api_database, monkeypatch
) -> None:
    from app.transport.http.public_lists import code_limits

    now = 1_000.0
    monkeypatch.setattr(code_limits.per_client, "limit", 2)
    monkeypatch.setattr(code_limits.per_client, "_clock", lambda: now)
    alice = await member(api_database, "alice")
    _wishlist_row, token, _ = await _wishlist(alice)
    anna = new_key()
    assert (await _reserve(token, _by_name(await _page(token))["Lamp"]["ref"], anna))[0] == 200
    guesser = f"guesser-{uuid4().hex[:8]}"
    for _ in range(2):
        assert (await _restore(token, new_key(), host=guesser))[0] == 404
        now += 20
    status, _body, headers = await _restore(token, anna, host=guesser)
    assert (status, headers["retry-after"]) == (429, "20"), "a minute from the first of them"
    now += 20
    assert (await _restore(token, anna, host=guesser))[0] == 200


async def test_wrong_codes_from_one_ipv6_network_count_as_one_client(
    api_database, monkeypatch
) -> None:
    from app.transport.http.public_lists import public_reserve_rate_limit

    # Out of the way: it is as strict, and would answer 429 first.
    monkeypatch.setattr(public_reserve_rate_limit, "_limit", 1000, raising=True)
    alice = await member(api_database, "alice")
    _row, token, _ = await _wishlist(alice)
    limit = config.THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE
    # Networks no other test has asked from: the limits outlive a test.
    site = f"2001:db8:{secrets.randbelow(0xFFFF):x}"
    one = [f"{site}:1::{n:x}" for n in range(1, limit + 2)]
    statuses = [(await _restore(token, new_key(), host=host))[0] for host in one]
    assert set(statuses[:limit]) == {404}
    assert statuses[limit] == 429
    assert (await _restore(token, new_key(), host=f"{site}:2::1"))[0] == 404


async def test_wrong_codes_on_the_list_read_count_one_ipv6_network_as_one_client(
    api_database, monkeypatch
) -> None:
    from app.transport.http.public_lists import public_list_rate_limit

    monkeypatch.setattr(public_list_rate_limit, "_limit", 1000, raising=True)
    alice = await member(api_database, "alice")
    _row, token, _ = await _wishlist(alice)
    anna = new_key()
    lamp = _by_name(await _page(token))["Lamp"]
    status, _, _ = await _reserve(token, lamp["ref"], anna)
    assert status == 200

    site = f"2001:db8:{secrets.randbelow(0xFFFF):x}"
    for n in range(1, config.THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE + 1):
        guess = await _page(token, new_key(), host=f"{site}:1::{n:x}")
        assert _by_name(guess)["Lamp"]["mine"] == 0
    # Even a right code is not read for that network now; it is for another.
    assert _by_name(await _page(token, anna, host=f"{site}:1::ffff"))["Lamp"]["mine"] is None
    assert _by_name(await _page(token, anna, host=f"{site}:2::1"))["Lamp"]["mine"] == 1
