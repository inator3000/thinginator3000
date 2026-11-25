"""An import is run once, however often it is started.

A start whose answer was lost and is sent again, a double click, or a second
tab that still shows the preview all repeat ``POST /imports/{id}/start``. The
repeat is answered with the import as it is (200), queued, running or done,
and runs nothing a second time. A repeat asking for something else than the
import runs with is still refused. Two starts at the same moment on
PostgreSQL queue it once and both get it.

Importing again what is already here: a Thing whose asset id is taken can be
left out (``skip``). The preview counts those, so "skipped" and "new" add up
before the start as the run finds them. An asset id is only a number each
workspace hands out, so the preview also says how many of the export's
Things are known to be here (``known_things``): most likely the same Thing (an export of
this workspace brought back), its taken asset id held by a Thing of the same
name. Only then is leaving the taken numbers out the safe default.
"""

from __future__ import annotations

import anyio
import pytest

from tests.export_support import fetch_export, import_own, things_by_name, upload_own
from tests.homebox_support import entity, homebox_zip, run_queued_import, upload_export
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

START = {"conflict_policy": "skip", "currency": "EUR", "tags": ["homebox"]}


async def _uploaded(alice: Member, data: bytes) -> dict:
    status, body = await upload_export(alice.token, alice.host, data, "export.zip")
    assert status == 201, body
    return body


async def _names(alice: Member) -> list[str]:
    page = await alice.ok("GET", "/api/things", limit=200)
    return sorted(thing["name"] for thing in page["items"])


async def test_a_repeated_start_answers_with_the_import_and_runs_it_once(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    garage = entity("Garage", place=True, asset_id=1)
    preview = await _uploaded(
        alice, homebox_zip([garage, entity("Lamp", parent=garage["id"], asset_id=2)])
    )
    path = f"/api/imports/{preview['id']}/start"

    first = await alice.ok("POST", path, START)
    again = await alice.ok("POST", path, START)

    assert first["status"] == again["status"] == "queued"
    assert again["id"] == preview["id"]
    assert await run_queued_import(api_database)
    assert not await run_queued_import(api_database)
    # Once it is done, the same start again is the finished import, not a new run.
    done = await alice.ok("POST", path, START)
    assert done["status"] == "done"
    assert done["result"]["places"] == 1 and done["result"]["things"] == 1
    assert not await run_queued_import(api_database)
    assert await _names(alice) == ["Garage", "Lamp"]


async def test_a_repeat_with_no_settings_is_the_same_start(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    preview = await _uploaded(alice, homebox_zip([entity("Lamp", asset_id=2)]))
    path = f"/api/imports/{preview['id']}/start"
    await alice.ok("POST", path, START)

    again = await alice.ok("POST", path, {})

    assert again["status"] == "queued"
    assert again["conflict_policy"] == "skip" and again["tags"] == ["homebox"]


@pytest.mark.parametrize(
    "other",
    [{"conflict_policy": "renumber"}, {"currency": "USD"}, {"tags": ["other"]}],
)
async def test_a_repeat_asking_for_other_settings_is_refused(api_database, storage, other) -> None:
    alice = await member(api_database, "alice")
    preview = await _uploaded(alice, homebox_zip([entity("Lamp", asset_id=2)]))
    path = f"/api/imports/{preview['id']}/start"
    await alice.ok("POST", path, START)

    status, body, _ = await alice.call("POST", path, {**START, **other})
    assert status == 409 and body["detail"]["code"] == "import.in_progress"

    assert await run_queued_import(api_database)
    status, body, _ = await alice.call("POST", path, {**START, **other})
    assert status == 409 and body["detail"]["code"] == "import.not_startable"
    assert await _names(alice) == ["Lamp"]


async def test_another_import_still_waits_for_the_one_running(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    first = await _uploaded(alice, homebox_zip([entity("Lamp")]))
    await alice.ok("POST", f"/api/imports/{first['id']}/start", START)
    # The second upload is refused while the first runs; one uploaded before
    # it started cannot start either.
    status, body = await upload_export(alice.token, alice.host, homebox_zip([entity("Chair")]))
    assert status == 409 and body["detail"]["code"] == "import.in_progress"


@pytest.mark.parametrize("api_database_url", ["postgresql"], indirect=True)
async def test_two_starts_at_once_queue_it_once_and_both_get_it(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    garage = entity("Garage", place=True, asset_id=1)
    preview = await _uploaded(
        alice, homebox_zip([garage, entity("Lamp", parent=garage["id"], asset_id=2)])
    )
    path = f"/api/imports/{preview['id']}/start"
    answers: list[tuple[int, dict]] = []

    async def start() -> None:
        status, body, _ = await alice.call("POST", path, START)
        answers.append((status, body))

    async with anyio.create_task_group() as group:
        for _ in range(4):
            group.start_soon(start)

    assert [status for status, _ in answers] == [200, 200, 200, 200], answers
    assert {body["id"] for _, body in answers} == {preview["id"]}
    assert {body["status"] for _, body in answers} == {"queued"}
    assert await run_queued_import(api_database)
    assert not await run_queued_import(api_database)
    assert await _names(alice) == ["Garage", "Lamp"]


async def test_skipped_and_new_add_up_as_the_preview_said(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Mine", asset_id=7)
    preview = await _uploaded(
        alice,
        homebox_zip(
            [
                entity("Lamp", asset_id=3),
                # Given twice in the export: the reader keeps the first one's.
                entity("Lamp again", asset_id=3),
                entity("Kettle", asset_id=7),
                entity("Chair", asset_id=4),
            ]
        ),
    )
    counts = preview["preview"]["counts"]
    skipped = preview["preview"]["asset_id_conflicts"]
    assert (skipped, counts["places"] + counts["things"] - skipped) == (1, 3)

    # Kettle is not Mine (another name): the card leaves the box unticked for it.
    assert preview["preview"]["known_things"] == 0
    # Ticked by the owner all the same, Kettle's taken 7 is left out.
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {"conflict_policy": "skip"})
    assert await run_queued_import(api_database)
    done = await alice.ok("GET", f"/api/imports/{preview['id']}")
    assert (done["result"]["skipped_conflicts"], done["result"]["things"]) == (1, 3)
    assert await _names(alice) == ["Chair", "Lamp", "Lamp again", "Mine"]


async def test_a_new_export_of_this_workspace_skips_what_is_here(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Lamp", asset_id=5)
    await alice.thing("Kettle", asset_id=6)
    data = (await fetch_export(alice)).raw
    await alice.thing("Chair", asset_id=8)
    await alice.ok("DELETE", f"/api/things/{(await things_by_name(alice))['Kettle']['id']}")

    status, preview = await upload_own(alice, data)
    assert status == 201
    # Lamp's 5 is taken (it is the same Lamp); Kettle's 6 is free again.
    assert preview["preview"]["already_imported"] == 0
    assert preview["preview"]["asset_id_conflicts"] == 1
    assert preview["preview"]["counts"]["things"] == 2

    done = await import_own(api_database, alice, data, conflict_policy="skip")
    assert done["result"]["skipped_conflicts"] == 1
    assert done["result"]["renumbered"] == 0
    assert sorted(await things_by_name(alice)) == ["Chair", "Kettle", "Lamp"]


async def test_an_export_of_this_workspace_brought_back_is_known_here(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Lamp", asset_id=5)
    await alice.thing("Kettle", asset_id=6)
    data = (await fetch_export(alice)).raw

    status, preview = await upload_own(alice, data)

    assert status == 201
    assert preview["preview"]["known_things"] == 2
    assert preview["preview"]["asset_id_conflicts"] == 2


async def test_a_newer_export_of_things_imported_before_is_known_here(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.thing("Lamp", asset_id=5)
    await import_own(api_database, bob, (await fetch_export(alice)).raw)
    await alice.thing("Chair", asset_id=8)

    # A new export: its refs carry another export id, so nothing matches as imported.
    status, preview = await upload_own(bob, (await fetch_export(alice)).raw)

    assert status == 201
    assert preview["preview"]["already_imported"] == 0
    assert preview["preview"]["known_things"] == 1
    assert preview["preview"]["asset_id_conflicts"] == 1


async def test_unrelated_things_with_the_same_numbers_are_not_known_here(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    for number, name in enumerate(["Drill", "Saw", "Ladder"], start=1):
        await alice.thing(name, asset_id=number)
        await bob.thing(f"Bob's {name}", asset_id=number)
    shed = entity("Shed", place=True, asset_id=1)
    homebox = await _uploaded(
        alice, homebox_zip([shed, entity("Bike", parent=shed["id"], asset_id=2)])
    )
    status, other = await upload_own(alice, (await fetch_export(bob)).raw)

    assert homebox["preview"]["asset_id_conflicts"] == 2
    assert homebox["preview"]["known_things"] == 0
    assert status == 201
    assert other["preview"]["asset_id_conflicts"] == 3
    assert other["preview"]["known_things"] == 0
