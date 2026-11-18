"""Dashboards as pages: shared ones that owners and editors add, rename, put
in order and delete; each member's own (viewers too), seen and changed only by
them; the last shared one stays; the one opened last is remembered."""

from __future__ import annotations

import pytest

from app.application.dashboard import cards
from tests.test_dashboard_all_pages import _fails
from tests.test_dashboard_cards import _home
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _page(who, name: str, scope: str = "personal") -> dict:
    return await who.ok("POST", "/api/dashboards", {"name": name, "scope": scope})


async def _names(who) -> list[tuple[str, str]]:
    body = await who.ok("GET", "/api/dashboards")
    return [(one["name"], one["scope"]) for one in body["dashboards"]]


async def test_shared_pages_come_first_then_the_members_own(api_database) -> None:
    alice = await member(api_database, "pages")
    await _home(alice)
    mine = await _page(alice, "  Mine  ")
    projects = await _page(alice, "Projects", "shared")
    assert (projects["scope"], projects["can_edit"]) == ("shared", True)
    assert (mine["name"], mine["scope"]) == ("Mine", "personal")
    assert await _names(alice) == [
        ("Home", "shared"),
        ("Projects", "shared"),
        ("Mine", "personal"),
    ]
    # A new page starts empty.
    cards = await alice.ok("GET", f"/api/dashboards/{projects['id']}/cards")
    assert cards["cards"] == []


async def test_a_viewer_has_pages_of_their_own_and_reads_the_shared_ones(api_database) -> None:
    alice = await member(api_database, "pageso")
    home = await _home(alice)
    secret = await _page(alice, "Alice only")
    viewer = await _joined(api_database, alice, "pagesv", "viewer")

    status, reply = await viewer("POST", "/api/dashboards", {"name": "Team", "scope": "shared"})
    assert status == 403 and reply["detail"]["code"] == "workspace.editor_required"
    status, own = await viewer("POST", "/api/dashboards", {"name": "Viewer's"})
    assert status == 201 and own["can_edit"] is True

    status, listed = await viewer("GET", "/api/dashboards")
    assert [(one["name"], one["can_edit"]) for one in listed["dashboards"]] == [
        ("Home", False),
        ("Viewer's", True),
    ]
    assert listed["can_add_shared"] is False
    # Their own page takes cards; the shared one does not, and Alice's own is none of theirs.
    status, _card = await viewer(
        "POST", f"/api/dashboards/{own['id']}/cards", {"query": "", "aggregate": "count"}
    )
    assert status == 201
    status, _reply = await viewer(
        "POST", f"/api/dashboards/{home}/cards", {"query": "", "aggregate": "count"}
    )
    assert status == 403
    for method, path, body in (
        ("GET", f"/api/dashboards/{secret['id']}/cards", None),
        ("PATCH", f"/api/dashboards/{secret['id']}", {"name": "Mine now"}),
        ("DELETE", f"/api/dashboards/{secret['id']}", None),
        ("PUT", "/api/dashboards/last", {"id": secret["id"]}),
    ):
        status, reply = await viewer(method, path, body)
        assert status == 404, (method, path, status)
    # Nor does Alice see the viewer's own.
    assert ("Viewer's", "personal") not in await _names(alice)


async def test_a_page_is_renamed_and_an_editors_own_is_made_shared(api_database) -> None:
    alice = await member(api_database, "pagesr")
    await _home(alice)
    mine = await _page(alice, "Draft")
    renamed = await alice.ok("PATCH", f"/api/dashboards/{mine['id']}", {"name": "Garage"})
    assert (renamed["name"], renamed["scope"]) == ("Garage", "personal")
    shared = await alice.ok("PATCH", f"/api/dashboards/{mine['id']}", {"scope": "shared"})
    assert shared["scope"] == "shared"
    assert await _names(alice) == [("Home", "shared"), ("Garage", "shared")]

    viewer = await _joined(api_database, alice, "pagesrv", "viewer")
    status, own = await viewer("POST", "/api/dashboards", {"name": "Viewer's"})
    status, reply = await viewer("PATCH", f"/api/dashboards/{own['id']}", {"scope": "shared"})
    assert status == 403 and reply["detail"]["code"] == "workspace.editor_required"
    status, reply = await viewer("PATCH", f"/api/dashboards/{own['id']}", {"name": "x" * 41})
    assert status == 422


async def test_a_page_goes_with_its_cards_but_the_last_shared_one_stays(api_database) -> None:
    alice = await member(api_database, "pagesd")
    home = await _home(alice)
    extra = await _page(alice, "Extra", "shared")
    await alice.ok(
        "POST", f"/api/dashboards/{extra['id']}/cards", {"query": "", "aggregate": "count"}
    )
    await alice.ok("PUT", "/api/dashboards/last", {"id": extra["id"]})
    status, _body, _ = await alice.call("DELETE", f"/api/dashboards/{extra['id']}")
    assert status == 204
    body = await alice.ok("GET", "/api/dashboards")
    assert [one["id"] for one in body["dashboards"]] == [home]
    assert body["last_id"] is None
    status, _reply, _ = await alice.call("GET", f"/api/dashboards/{extra['id']}/cards")
    assert status == 404

    status, reply, _ = await alice.call("DELETE", f"/api/dashboards/{home}")
    assert status == 422 and reply["detail"]["code"] == "dashboard.last_shared"
    # A member's own pages all go.
    mine = await _page(alice, "Mine")
    status, _body, _ = await alice.call("DELETE", f"/api/dashboards/{mine['id']}")
    assert status == 204


async def test_pages_are_put_in_order_within_their_scope(api_database) -> None:
    alice = await member(api_database, "pageso2")
    home = await _home(alice)
    one = await _page(alice, "One", "shared")
    two = await _page(alice, "Two", "shared")
    mine = await _page(alice, "Mine")
    body = await alice.ok("PUT", "/api/dashboards/order", {"ids": [two["id"], home, one["id"]]})
    assert [page["name"] for page in body["dashboards"]] == ["Two", "Home", "One", "Mine"]
    # A page left out, or one of another scope: they changed meanwhile.
    for ids in ([two["id"], home], [two["id"], home, one["id"], mine["id"]]):
        status, reply, _ = await alice.call("PUT", "/api/dashboards/order", {"ids": ids})
        assert status == 409 and reply["detail"]["code"] == "dashboard.order_stale"
    viewer = await _joined(api_database, alice, "pagesov", "viewer")
    status, _reply = await viewer(
        "PUT", "/api/dashboards/order", {"ids": [home, one["id"], two["id"]]}
    )
    assert status == 403
    first = await viewer("POST", "/api/dashboards", {"name": "A"})
    second = await viewer("POST", "/api/dashboards", {"name": "B"})
    status, body = await viewer(
        "PUT", "/api/dashboards/order", {"ids": [second[1]["id"], first[1]["id"]]}
    )
    assert status == 200
    assert [page["name"] for page in body["dashboards"]][-2:] == ["B", "A"]


async def test_an_order_whose_answer_fails_saves_nothing(api_database, monkeypatch) -> None:
    alice = await member(api_database, "pageso3")
    home = await _home(alice)
    one = await _page(alice, "One", "shared")
    before = await _names(alice)

    def broken(*_args, **_kwargs):
        raise RuntimeError("a page could not be shown")

    # Each page in the answer is shown by this one.
    monkeypatch.setattr(cards, "dashboard_out", broken)
    await _fails(alice.call("PUT", "/api/dashboards/order", {"ids": [one["id"], home]}))
    monkeypatch.undo()

    # The order was not kept, so the order sent again is the change it was.
    assert await _names(alice) == before
    body = await alice.ok("PUT", "/api/dashboards/order", {"ids": [one["id"], home]})
    assert [page["name"] for page in body["dashboards"]] == ["One", "Home"]


async def test_the_page_opened_last_is_remembered_per_member(api_database) -> None:
    alice = await member(api_database, "pagesl")
    await _home(alice)
    projects = await _page(alice, "Projects", "shared")
    status, _body, _ = await alice.call("PUT", "/api/dashboards/last", {"id": projects["id"]})
    assert status == 204
    assert (await alice.ok("GET", "/api/dashboards"))["last_id"] == projects["id"]
    viewer = await _joined(api_database, alice, "pageslv", "viewer")
    status, listed = await viewer("GET", "/api/dashboards")
    assert listed["last_id"] is None
    # Another workspace's member names Alice's pages in vain.
    bob = await member(api_database, "pageslb")
    for path, body in (
        ("/api/dashboards/last", {"id": projects["id"]}),
        ("/api/dashboards/order", {"ids": [projects["id"]]}),
    ):
        status, _reply, _ = await bob.call("PUT", path, body)
        assert status == 404, path


async def test_a_scope_holds_twenty_pages(api_database) -> None:
    alice = await member(api_database, "pagesn")
    await _home(alice)
    for n in range(19):
        await _page(alice, f"S{n}", "shared")
    status, reply, _ = await alice.call(
        "POST", "/api/dashboards", {"name": "One more", "scope": "shared"}
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.limit"
    # Her own are counted apart.
    await _page(alice, "Mine")
