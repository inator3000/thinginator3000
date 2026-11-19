"""Adding a Thing to a static list while another request deletes it answers
404, as adding one already deleted does, never a 500.

On PostgreSQL the insert used to wait on the deleted row and then fail its
foreign key. The race needs the two requests at once, so each round sends
both together; runs on SQLite and PostgreSQL.
"""

from __future__ import annotations

import asyncio

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio

ROUNDS = 12


async def _outcome(call) -> int | str:
    try:
        status, _body, _ = await call
    except Exception as error:  # the app let it out: a 500 in production
        return f"unhandled {type(error).__name__}"
    return status


async def test_adding_a_thing_while_it_is_deleted_answers_404_or_adds_it(api_database) -> None:
    alice = await member(api_database, "alice")
    the_list = await alice.ok("POST", "/api/lists", {"name": "Spares", "kind": "static"})
    seen = []
    for round_ in range(ROUNDS):
        victim = await alice.thing(f"victim {round_}")
        deleted, added = await asyncio.gather(
            _outcome(alice.call("DELETE", f"/api/things/{victim['id']}")),
            _outcome(
                alice.call("POST", f"/api/lists/{the_list['id']}/items", {"thing_id": victim["id"]})
            ),
        )
        seen.append((deleted, added))

    assert all(deleted == 200 and added in (201, 404) for deleted, added in seen), seen
    # Whichever came first, the deleted Thing is not left in the list.
    items = await alice.ok("GET", f"/api/lists/{the_list['id']}/items")
    assert items["items"] == [], items
