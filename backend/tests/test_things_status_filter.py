"""``GET /things?status=``: one status, or several when repeated (what a Thing
page's Inside asks for while it leaves the gone ones out), across pages.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _shelf(alice) -> dict:
    shelf = await alice.thing("Полиця", is_place=True)
    for name, status in [
        ("Кавоварка", "owned"),
        ("Лампа", "gone"),
        ("Дриль", "wanted"),
        ("Чайник", "owned"),
        ("Bike", "gone"),
    ]:
        await alice.thing(name, status=status, parent_id=shelf["id"])
    return shelf


async def test_repeated_statuses_list_the_things_of_any_of_them(api_database) -> None:
    alice = await member(api_database, "alice")
    shelf = await _shelf(alice)
    inside = f"/api/things?parent_id={shelf['id']}"

    kept = await alice.ok("GET", f"{inside}&status=owned&status=wanted")
    gone = await alice.ok("GET", f"{inside}&status=gone")

    assert [item["name"] for item in kept["items"]] == ["Дриль", "Кавоварка", "Чайник"]
    assert kept["total"] == 3
    assert [item["name"] for item in gone["items"]] == ["Bike", "Лампа"]
    assert gone["total"] == 2
    # The same status twice is that status.
    twice = await alice.ok("GET", f"{inside}&status=gone&status=gone")
    assert twice["total"] == 2


async def test_pages_of_several_statuses_follow_on(api_database) -> None:
    alice = await member(api_database, "alice")
    shelf = await _shelf(alice)
    inside = f"/api/things?parent_id={shelf['id']}&limit=2&sort=name"

    first = await alice.ok("GET", f"{inside}&status=wanted&status=owned")
    second = await alice.ok(
        "GET", f"{inside}&status=owned&status=wanted&cursor={first['next_cursor']}"
    )

    assert [item["name"] for item in first["items"] + second["items"]] == [
        "Дриль",
        "Кавоварка",
        "Чайник",
    ]
    assert second["has_more"] is False
    # A cursor stays with the statuses it was made for.
    status, _body, _cookies = await alice.call(
        "GET", f"{inside}&status=gone&cursor={first['next_cursor']}"
    )
    assert status == 400


async def test_an_unknown_status_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")

    status, _body, _cookies = await alice.call("GET", "/api/things?status=owned&status=lost")

    assert status == 422
