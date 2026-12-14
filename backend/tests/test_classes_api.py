"""Classes as a client sees them: templates, values, slots and what is missing.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database (the release gate's PostgreSQL leg).
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _classes(alice) -> dict:
    """Memory module (capacity GB); Server (Serial required text, CPU min 1 max 1,
    RAM max 2 accepting Memory module, PSU min 1, GPU optional)."""

    memory = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Memory module", "fields": [{"name": "Capacity", "type": "number", "unit": "GB"}]},
    )
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "description": "Rack or tower machines",
            "fields": [
                {"name": "Serial", "type": "text", "required": True},
                {"name": "CPU", "type": "item", "min": 1, "max": 1},
                {"name": "RAM", "type": "item", "max": 2, "accepts_class_ids": [memory["id"]]},
                {"name": "PSU", "type": "item", "min": 1},
                {"name": "GPU", "type": "item"},
            ],
        },
    )
    return {"memory": memory, "server": server, "f": {f["name"]: f for f in server["fields"]}}


def _block(thing: dict, class_name: str) -> dict:
    return next(block for block in thing["applied_classes"] if block["name"] == class_name)


def _field(thing: dict, class_name: str, field_name: str) -> dict:
    return next(f for f in _block(thing, class_name)["fields"] if f["name"] == field_name)


async def _events(alice, thing_id: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing_id}/events"))["items"]


async def test_class_crud_keeps_fields_in_order_and_names_unique(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    server = c["server"]
    assert [f["name"] for f in server["fields"]] == ["Serial", "CPU", "RAM", "PSU", "GPU"]
    ram = c["f"]["RAM"]
    assert (ram["type"], ram["min"], ram["max"]) == ("item", 0, 2)
    assert ram["accepts_classes"] == [{"id": c["memory"]["id"], "name": "Memory module"}]
    assert server["things_count"] == 0

    listed = await alice.ok("GET", "/api/classes")
    assert [cls["name"] for cls in listed["items"]] == ["Memory module", "Server"]

    status, body, _ = await alice.call("POST", "/api/classes", {"name": "  server "})
    assert status == 409 and body["detail"]["code"] == "class.name_taken"

    # Rename a field, move it, add one, drop one: one PUT.
    kept = [c["f"][name] for name in ("RAM", "Serial", "CPU", "PSU")]
    edited = await alice.edit_class_ok(
        f"/api/classes/{server['id']}",
        {
            "name": "Server",
            "fields": [
                {"id": kept[0]["id"], "name": "Memory", "type": "item", "max": 2},
                {"id": kept[1]["id"], "name": "Serial", "type": "text", "required": True},
                {"id": kept[2]["id"], "name": "CPU", "type": "item", "min": 1, "max": 1},
                {"id": kept[3]["id"], "name": "PSU", "type": "item", "min": 1},
                {"name": "Rack units", "type": "number", "unit": "U"},
            ],
        },
    )
    assert [f["name"] for f in edited["fields"]] == ["Memory", "Serial", "CPU", "PSU", "Rack units"]
    assert edited["fields"][0]["id"] == ram["id"]
    assert edited["fields"][0]["accepts_classes"] == []
    assert edited["description"] is None

    status, body, _ = await alice.edit_class(
        f"/api/classes/{server['id']}",
        {"name": "Memory module", "fields": []},
    )
    assert status == 409 and body["detail"]["code"] == "class.name_taken"
    status, body, _ = await alice.edit_class(
        f"/api/classes/{server['id']}",
        {
            "name": "Server",
            "fields": [{"id": c["memory"]["fields"][0]["id"], "name": "x", "type": "text"}],
        },
    )
    assert status == 422 and body["detail"]["code"] == "class.field_unknown"


async def test_field_settings_must_fit_their_type(api_database) -> None:
    alice = await member(api_database, "alice")
    for fields in (
        [{"name": "A", "type": "text", "min": 1}],
        [{"name": "A", "type": "text", "unit": "GB"}],
        [{"name": "A", "type": "item", "required": True}],
        [{"name": "A", "type": "item", "min": 3, "max": 2}],
        [{"name": "A", "type": "item", "max": 0}],
        [{"name": "A", "type": "number"}, {"name": "a", "type": "text"}],
        [{"name": "A", "type": "colour"}],
    ):
        status, body, _ = await alice.call("POST", "/api/classes", {"name": "X", "fields": fields})
        assert status == 422, (fields, body)
    status, body, _ = await alice.call(
        "POST",
        "/api/classes",
        {
            "name": "X",
            "fields": [
                {
                    "name": "A",
                    "type": "item",
                    "accepts_class_ids": [str(__import__("uuid").uuid4())],
                }
            ],
        },
    )
    assert status == 404 and body["detail"]["code"] == "class.accepts_class_not_found"


async def test_a_thing_page_shows_values_slots_and_what_is_missing(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    f = c["f"]
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    assert server["classes"] == [{"id": c["server"]["id"], "name": "Server"}]
    assert server["missing_required"] == ["Serial", "CPU", "PSU"]

    cpu = await alice.thing("Ryzen 9", parent_id=server["id"], slot_field_id=f["CPU"]["id"])
    ram = await alice.thing(
        "Kingston 32 GB",
        parent_id=server["id"],
        slot_field_id=f["RAM"]["id"],
        class_ids=[c["memory"]["id"]],
        field_values=[{"field_id": c["memory"]["fields"][0]["id"], "value": "32.0"}],
    )
    loose = await alice.thing("Zip ties", parent_id=server["id"])
    assert cpu["slot"]["field_name"] == "CPU" and cpu["slot"]["class_name"] == "Server"
    assert _field(ram, "Memory module", "Capacity")["value"] == "32"

    page = await alice.ok(
        "PUT",
        f"/api/things/{server['id']}/fields",
        {"values": [{"field_id": f["Serial"]["id"], "value": " SN-1 "}]},
    )
    assert _field(page, "Server", "Serial") | {"slot": None} == {
        "id": f["Serial"]["id"],
        "name": "Serial",
        "type": "text",
        "unit": None,
        "options": [],
        "required": True,
        "value": "SN-1",
        "missing": False,
        "slot": None,
        "follows": None,
        "unfollowed": False,
        # Its own field, not one from a class Server extends.
        "from_class": None,
    }
    ram_slot = _field(page, "Server", "RAM")["slot"]
    assert (ram_slot["min"], ram_slot["max"], ram_slot["count"]) == (0, 2, 1)
    assert (ram_slot["free"], ram_slot["missing"], ram_slot["overridden"]) == (1, 0, False)
    assert [child["name"] for child in ram_slot["children"]] == ["Kingston 32 GB"]
    assert ram_slot["off_class_ids"] == []
    psu = _field(page, "Server", "PSU")
    assert psu["missing"] is True and psu["slot"]["missing"] == 1
    assert _field(page, "Server", "GPU")["slot"]["free"] is None
    assert page["missing_required"] == ["PSU"]
    assert page["children_count"] == 3

    # "Inside" is what fills no slot.
    inside = await alice.ok("GET", "/api/things", parent_id=server["id"], slotted="false")
    assert [item["name"] for item in inside["items"]] == [loose["name"]]
    of_class = await alice.ok("GET", "/api/things", class_id=c["memory"]["id"])
    assert [item["name"] for item in of_class["items"]] == ["Kingston 32 GB"]


async def test_a_full_slot_refuses_one_more_thing_however_it_arrives(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    ram = c["f"]["RAM"]["id"]
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    for n in (1, 2):
        await alice.thing(f"DIMM {n}", parent_id=server["id"], slot_field_id=ram)

    status, body, _ = await alice.call(
        "POST", "/api/things", {"name": "DIMM 3", "parent_id": server["id"], "slot_field_id": ram}
    )
    assert status == 409 and body["detail"]["code"] == "thing.slot_full"
    assert body["detail"]["params"] == {"max": 2}

    third = await alice.thing("DIMM 3", parent_id=server["id"])
    status, body, _ = await alice.call(
        "PUT", f"/api/things/{third['id']}/slot", {"slot_field_id": ram}
    )
    assert status == 409 and body["detail"]["code"] == "thing.slot_full"
    elsewhere = await alice.thing("DIMM 4")
    status, body, _ = await alice.call(
        "POST",
        f"/api/things/{elsewhere['id']}/move",
        {"parent_id": server["id"], "slot_field_id": ram},
    )
    assert status == 409 and body["detail"]["code"] == "thing.slot_full"
    # Refused moves change nothing.
    assert (await alice.ok("GET", f"/api/things/{elsewhere['id']}"))["parent_id"] is None
    page = await alice.ok("GET", f"/api/things/{server['id']}")
    assert _field(page, "Server", "RAM")["slot"]["count"] == 2


async def test_a_slot_must_belong_to_a_class_the_parent_carries(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    f = c["f"]
    plain = await alice.thing("Shelf")
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    for payload in (
        {"name": "x", "parent_id": plain["id"], "slot_field_id": f["RAM"]["id"]},
        {"name": "x", "slot_field_id": f["RAM"]["id"]},
        # A text field holds no Things.
        {"name": "x", "parent_id": server["id"], "slot_field_id": f["Serial"]["id"]},
    ):
        status, body, _ = await alice.call("POST", "/api/things", payload)
        assert status == 422 and body["detail"]["code"] == "thing.slot_not_in_class", payload
    status, body, _ = await alice.call(
        "PUT", f"/api/things/{plain['id']}/slots/{f['RAM']['id']}", {"min": 0, "max": 4}
    )
    assert status == 422 and body["detail"]["code"] == "thing.slot_not_in_class"
    status, body, _ = await alice.call(
        "PUT",
        f"/api/things/{plain['id']}/fields",
        {"values": [{"field_id": f["Serial"]["id"], "value": "x"}]},
    )
    assert status == 422 and body["detail"]["code"] == "thing.field_not_applicable"


async def test_a_slot_takes_a_thing_of_another_class_and_flags_it(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    ram = c["f"]["RAM"]["id"]
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    stick = await alice.thing("USB stick", parent_id=server["id"], slot_field_id=ram)
    module = await alice.thing(
        "Kingston", parent_id=server["id"], slot_field_id=ram, class_ids=[c["memory"]["id"]]
    )
    assert stick["slot"]["off_class"] is True
    assert stick["slot"]["accepts_classes"][0]["name"] == "Memory module"
    assert module["slot"]["off_class"] is False
    page = await alice.ok("GET", f"/api/things/{server['id']}")
    assert _field(page, "Server", "RAM")["slot"]["off_class_ids"] == [stick["id"]]
    # Giving it the class settles it.
    await alice.ok("POST", f"/api/things/{stick['id']}/classes", {"class_id": c["memory"]["id"]})
    page = await alice.ok("GET", f"/api/things/{server['id']}")
    assert _field(page, "Server", "RAM")["slot"]["off_class_ids"] == []


async def test_a_things_own_slot_limits_replace_the_class_ones(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    ram = c["f"]["RAM"]["id"]
    eva = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    other = await alice.thing("eva-03", class_ids=[c["server"]["id"]])
    for n in (1, 2):
        await alice.thing(f"DIMM {n}", parent_id=eva["id"], slot_field_id=ram)

    page = await alice.ok("PUT", f"/api/things/{eva['id']}/slots/{ram}", {"min": 2, "max": 4})
    slot = _field(page, "Server", "RAM")["slot"]
    assert (slot["min"], slot["max"], slot["class_min"], slot["class_max"]) == (2, 4, 0, 2)
    assert (slot["overridden"], slot["free"], slot["count"]) == (True, 2, 2)
    for n in (3, 4):
        await alice.thing(f"DIMM {n}", parent_id=eva["id"], slot_field_id=ram)
    status, body, _ = await alice.call(
        "POST", "/api/things", {"name": "DIMM 5", "parent_id": eva["id"], "slot_field_id": ram}
    )
    assert status == 409 and body["detail"]["params"] == {"max": 4}
    # The class and its other Things keep their limits.
    other_page = await alice.ok("GET", f"/api/things/{other['id']}")
    assert _field(other_page, "Server", "RAM")["slot"]["max"] == 2
    assert (await alice.ok("GET", f"/api/classes/{c['server']['id']}"))["fields"][2]["max"] == 2

    # A raised minimum is what the Thing needs; clearing goes back to the class's.
    await alice.ok("PUT", f"/api/things/{other['id']}/slots/{ram}", {"min": 1, "max": None})
    other_page = await alice.ok("GET", f"/api/things/{other['id']}")
    assert "RAM" in other_page["missing_required"]
    assert _field(other_page, "Server", "RAM")["slot"]["max"] is None
    cleared = await alice.ok("DELETE", f"/api/things/{other['id']}/slots/{ram}")
    assert _field(cleared, "Server", "RAM")["slot"]["overridden"] is False
    assert "RAM" not in cleared["missing_required"]

    status, _body, _ = await alice.call(
        "PUT", f"/api/things/{eva['id']}/slots/{ram}", {"min": 3, "max": 2}
    )
    assert status == 422

    events = await _events(alice, other["id"])
    overrides = [e["payload"] for e in events if e["event_type"] == "slots_overridden"]
    assert overrides[0]["from"] == {"min": 1, "max": None} and overrides[0]["to"] is None
    assert overrides[1]["to"] == {"min": 1, "max": None}


async def test_removing_a_class_empties_its_slots_and_values_only(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    f = c["f"]
    display = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Display", "fields": [{"name": "Size", "type": "number", "unit": "″"}]},
    )
    size = display["fields"][0]["id"]
    server = await alice.thing(
        "eva-02",
        class_ids=[c["server"]["id"], display["id"]],
        field_values=[
            {"field_id": f["Serial"]["id"], "value": "SN-1"},
            {"field_id": size, "value": "27"},
        ],
    )
    cpu = await alice.thing("Ryzen 9", parent_id=server["id"], slot_field_id=f["CPU"]["id"])

    page = await alice.ok("DELETE", f"/api/things/{server['id']}/classes/{c['server']['id']}")
    assert [block["name"] for block in page["applied_classes"]] == ["Display"]
    assert _field(page, "Display", "Size")["value"] == "27"
    assert page["children_count"] == 1
    cpu_now = await alice.ok("GET", f"/api/things/{cpu['id']}")
    assert cpu_now["parent_id"] == server["id"]
    assert cpu_now["slot_field_id"] is None and cpu_now["slot"] is None

    # Applied again: its old values come back from the archive; the slot stays empty.
    again = await alice.ok(
        "POST", f"/api/things/{server['id']}/classes", {"class_id": c["server"]["id"]}
    )
    assert [block["name"] for block in again["applied_classes"]] == ["Display", "Server"]
    assert _field(again, "Server", "Serial")["value"] == "SN-1"
    assert _field(again, "Server", "CPU")["slot"]["count"] == 0

    status, body, _ = await alice.call(
        "DELETE", f"/api/things/{cpu['id']}/classes/{c['server']['id']}"
    )
    assert status == 404 and body["detail"]["code"] == "thing.class_not_applied"

    kinds = [e["event_type"] for e in await _events(alice, server["id"])]
    assert kinds.count("class_applied") == 3 and "class_removed" in kinds
    removed = next(
        e["payload"]
        for e in await _events(alice, server["id"])
        if e["event_type"] == "class_removed"
    )
    assert removed["archived_values"] == 1 and removed["cleared_slots"] == 1
    assert removed["dropped_values"] == 0
    cpu_events = await _events(alice, cpu["id"])
    assert cpu_events[0]["event_type"] == "slot_changed"
    assert cpu_events[0]["payload"]["to"] is None
    assert cpu_events[0]["payload"]["reason"] == "class_removed"


async def test_a_field_in_use_keeps_its_type_and_a_deleted_one_lets_go(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    f = c["f"]
    server = await alice.thing(
        "eva-02",
        class_ids=[c["server"]["id"]],
        field_values=[{"field_id": f["Serial"]["id"], "value": "SN-1"}],
    )
    gpu = await alice.thing("RTX", parent_id=server["id"], slot_field_id=f["GPU"]["id"])
    fields = [
        {"id": f["Serial"]["id"], "name": "Serial", "type": "number"},
        {"id": f["CPU"]["id"], "name": "CPU", "type": "item", "min": 1, "max": 1},
        {"id": f["RAM"]["id"], "name": "RAM", "type": "item", "max": 2},
        {"id": f["PSU"]["id"], "name": "PSU", "type": "text"},
        {"id": f["GPU"]["id"], "name": "GPU", "type": "item"},
    ]
    status, body, _ = await alice.edit_class(
        f"/api/classes/{c['server']['id']}", {"name": "Server", "fields": fields}
    )
    assert status == 409 and body["detail"]["code"] == "class.field_type_in_use"
    assert body["detail"]["params"] == {
        "field": "Serial",
        "values_count": 1,
        "slotted_count": 0,
        "unconverted_count": 1,
        "type": "number",
        "archivable": True,
    }

    # PSU holds nothing, so its type may change; Serial and GPU go, with what they held.
    usage = await alice.ok("GET", f"/api/classes/{c['server']['id']}")
    assert {x["name"]: (x["values_count"], x["slotted_count"]) for x in usage["fields"]} == {
        "Serial": (1, 0),
        "CPU": (0, 0),
        "RAM": (0, 0),
        "PSU": (0, 0),
        "GPU": (0, 1),
    }
    edited = await alice.edit_class_ok(
        f"/api/classes/{c['server']['id']}",
        {"name": "Server", "fields": [fields[1], fields[2], fields[3]]},
    )
    assert [(x["name"], x["type"]) for x in edited["fields"]] == [
        ("CPU", "item"),
        ("RAM", "item"),
        ("PSU", "text"),
    ]
    gpu_now = await alice.ok("GET", f"/api/things/{gpu['id']}")
    assert gpu_now["parent_id"] == server["id"] and gpu_now["slot_field_id"] is None
    page = await alice.ok("GET", f"/api/things/{server['id']}")
    assert [x["name"] for x in _block(page, "Server")["fields"]] == ["CPU", "RAM", "PSU"]
    server_events = await _events(alice, server["id"])
    assert server_events[0]["event_type"] == "class_fields_removed"
    # Serial's value is archived, not gone.
    assert server_events[0]["payload"]["dropped_values"] == []
    assert server_events[0]["payload"]["archived_values"] == ["Serial"]
    assert (await _events(alice, gpu["id"]))[0]["payload"]["reason"] == "field_removed"


async def test_deleting_a_class_things_carry_needs_detach(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    stick = await alice.thing("Kingston", class_ids=[c["memory"]["id"]])

    status, body, _ = await alice.call("DELETE", f"/api/classes/{c['memory']['id']}")
    assert status == 409 and body["detail"]["code"] == "class.in_use"
    assert body["detail"]["params"] == {"things_count": 1}

    gone = await alice.ok("DELETE", f"/api/classes/{c['memory']['id']}", detach="true")
    assert gone == {"ok": True, "detached_things": 1}
    assert (await alice.ok("GET", f"/api/things/{stick['id']}"))["classes"] == []
    # The RAM slot that asked for it takes anything now.
    server = await alice.ok("GET", f"/api/classes/{c['server']['id']}")
    assert server["fields"][2]["accepts_classes"] == []
    status, _body, _ = await alice.call("GET", f"/api/classes/{c['memory']['id']}")
    assert status == 404
    removed = (await _events(alice, stick["id"]))[0]
    assert removed["event_type"] == "class_removed"
    assert removed["payload"]["reason"] == "class_deleted"


async def test_moving_out_of_the_parent_leaves_the_slot(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    psu = c["f"]["PSU"]["id"]
    eva = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    eva3 = await alice.thing("eva-03", class_ids=[c["server"]["id"]])
    unit = await alice.thing("Corsair RM850", parent_id=eva["id"], slot_field_id=psu)

    moved = await alice.ok("POST", f"/api/things/{unit['id']}/move", {"parent_id": eva3["id"]})
    assert moved["slot_field_id"] is None
    moved = await alice.ok(
        "POST", f"/api/things/{unit['id']}/move", {"parent_id": eva["id"], "slot_field_id": psu}
    )
    assert moved["slot"]["field_name"] == "PSU"
    # Same parent, slot only.
    slotless = await alice.ok("PUT", f"/api/things/{unit['id']}/slot", {"slot_field_id": None})
    assert slotless["slot"] is None and slotless["parent_id"] == eva["id"]
    await alice.ok("PUT", f"/api/things/{unit['id']}/slot", {"slot_field_id": psu})

    # Its parent deleted with "move to parent": up one level, out of the slot.
    rack = await alice.thing("Rack")
    await alice.ok("POST", f"/api/things/{eva['id']}/move", {"parent_id": rack["id"]})
    await alice.ok("DELETE", f"/api/things/{eva['id']}", children="move_to_parent")
    after = await alice.ok("GET", f"/api/things/{unit['id']}")
    assert after["parent_id"] == rack["id"] and after["slot_field_id"] is None

    kinds = [e["event_type"] for e in await _events(alice, unit["id"])]
    assert kinds[:3] == ["moved", "slot_changed", "slot_changed"]
    eva3_kinds = [e["event_type"] for e in await _events(alice, eva3["id"])]
    assert "slot_filled" not in eva3_kinds


async def test_a_move_within_the_same_parent_fills_switches_and_empties_slots(
    api_database,
) -> None:
    # The Fill picker sends a move to the holder a candidate already sits in.
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    ram, gpu = c["f"]["RAM"]["id"], c["f"]["GPU"]["id"]
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    dimm = await alice.thing("Kingston", parent_id=server["id"], class_ids=[c["memory"]["id"]])

    async def move(**body):
        return await alice.call(
            "POST", f"/api/things/{dimm['id']}/move", {"parent_id": server["id"], **body}
        )

    def slot_change(events: list[dict]) -> tuple:
        payload = events[0]["payload"]
        return (
            events[0]["event_type"],
            payload["from"] and payload["from"]["name"],
            payload["to"] and payload["to"]["name"],
        )

    def holder_entries(events: list[dict], count: int) -> list[tuple[str, str]]:
        return sorted((e["event_type"], e["payload"]["field"]["name"]) for e in events[:count])

    status, filled, _ = await move(slot_field_id=ram)
    assert status == 200 and filled["slot_field_id"] == ram
    assert filled["parent_id"] == server["id"]
    assert slot_change(await _events(alice, dimm["id"])) == ("slot_changed", None, "RAM")
    assert holder_entries(await _events(alice, server["id"]), 1) == [("slot_filled", "RAM")]

    status, switched, _ = await move(slot_field_id=gpu)
    assert status == 200 and switched["slot_field_id"] == gpu
    assert slot_change(await _events(alice, dimm["id"])) == ("slot_changed", "RAM", "GPU")
    assert holder_entries(await _events(alice, server["id"]), 2) == [
        ("slot_cleared", "RAM"),
        ("slot_filled", "GPU"),
    ]

    for n in (1, 2):
        await alice.thing(f"DIMM {n}", parent_id=server["id"], slot_field_id=ram)
    status, body, _ = await move(slot_field_id=ram)
    assert status == 409 and body["detail"]["code"] == "thing.slot_full"
    assert (await alice.ok("GET", f"/api/things/{dimm['id']}"))["slot_field_id"] == gpu

    # No slot named: it leaves the one it is in and stays inside, as the
    # move contract says.
    status, emptied, _ = await move()
    assert status == 200 and emptied["slot_field_id"] is None
    assert emptied["parent_id"] == server["id"]
    assert slot_change(await _events(alice, dimm["id"])) == ("slot_changed", "GPU", None)
    assert holder_entries(await _events(alice, server["id"]), 1) == [("slot_cleared", "GPU")]
    status, _same, _ = await move()
    assert status == 200
    assert (await _events(alice, dimm["id"]))[0]["payload"]["from"]["name"] == "GPU"


async def test_candidates_list_the_accepted_class_first_and_flag_moves(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    ram = c["f"]["RAM"]["id"]
    rack = await alice.thing("Rack")
    eva = await alice.thing("eva-02", parent_id=rack["id"], class_ids=[c["server"]["id"]])
    eva3 = await alice.thing("eva-03", class_ids=[c["server"]["id"]])
    await alice.thing("DIMM in", parent_id=eva["id"], slot_field_id=ram)
    await alice.thing("Loose DIMM", parent_id=eva["id"], class_ids=[c["memory"]["id"]])
    # Gone Things are nowhere to install: not inside (the Inside card hides
    # this one), nor among the accepted class from elsewhere.
    await alice.thing(
        "Gone DIMM", parent_id=eva["id"], class_ids=[c["memory"]["id"]], status="gone"
    )
    await alice.thing("Gone spare", class_ids=[c["memory"]["id"]], status="gone")
    await alice.thing("Spare DIMM", class_ids=[c["memory"]["id"]])
    await alice.thing(
        "Other DIMM", parent_id=eva3["id"], slot_field_id=ram, class_ids=[c["memory"]["id"]]
    )
    await alice.thing("Cable")
    await alice.thing("Запасна планка", class_ids=[c["memory"]["id"]])

    found = await alice.ok("GET", f"/api/things/{eva['id']}/slots/{ram}/candidates")
    assert found["accepts_classes"][0]["name"] == "Memory module"
    # Loose inside eva-02 already: first, and in no other group.
    assert [(x["thing"]["name"], x["will_move"]) for x in found["inside"]] == [
        ("Loose DIMM", False)
    ]
    # Loose ones first; the one in eva-03's slot, which filling takes out, last.
    assert [(x["thing"]["name"], x["will_move"]) for x in found["accepted"]] == [
        ("Spare DIMM", False),
        ("Запасна планка", False),
        ("Other DIMM", True),
    ]
    # Not itself, not the rack it is in, not what already fills the slot.
    assert [x["thing"]["name"] for x in found["others"]] == ["Cable", "eva-03"]
    searched = await alice.ok("GET", f"/api/things/{eva['id']}/slots/{ram}/candidates", q="spare")
    assert [x["thing"]["name"] for x in searched["accepted"]] == ["Spare DIMM"]
    assert searched["inside"] == []
    assert searched["others"] == []
    # The search narrows what is inside too.
    searched = await alice.ok("GET", f"/api/things/{eva['id']}/slots/{ram}/candidates", q="loose")
    assert [x["thing"]["name"] for x in searched["inside"]] == ["Loose DIMM"]
    assert searched["accepted"] == []
    # A Cyrillic name in another case, on every database.
    searched = await alice.ok("GET", f"/api/things/{eva['id']}/slots/{ram}/candidates", q="ПЛАНКА")
    assert [x["thing"]["name"] for x in searched["accepted"]] == ["Запасна планка"]


async def test_a_number_finer_than_a_field_keeps_is_refused_not_rounded(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    capacity = c["memory"]["fields"][0]["id"]
    stick = await alice.thing("Kingston", class_ids=[c["memory"]["id"]])
    path = f"/api/things/{stick['id']}/fields"
    await alice.ok("PUT", path, {"values": [{"field_id": capacity, "value": "8"}]})

    for fine in ("0.0000001", "1.23456789", "16,0000004"):
        status, body, _ = await alice.call(
            "PUT", path, {"values": [{"field_id": capacity, "value": fine}]}
        )
        assert status == 422 and body["detail"]["code"] == "thing.invalid_number", fine
        assert body["detail"]["params"]["decimals"] == 6
        assert "6 decimals" in body["detail"]["message"]
    page = await alice.ok("GET", f"/api/things/{stick['id']}")
    assert _field(page, "Memory module", "Capacity")["value"] == "8"
    # Zeros past the sixth decimal change nothing: kept.
    page = await alice.ok("PUT", path, {"values": [{"field_id": capacity, "value": "2.500000000"}]})
    assert _field(page, "Memory module", "Capacity")["value"] == "2.5"


async def test_number_fields_take_numbers_only(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    capacity = c["memory"]["fields"][0]["id"]
    stick = await alice.thing("Kingston", class_ids=[c["memory"]["id"]])
    for text, shown in (("16", "16"), ("2,50", "2.5"), ("0.000001", "0.000001")):
        page = await alice.ok(
            "PUT",
            f"/api/things/{stick['id']}/fields",
            {"values": [{"field_id": capacity, "value": text}]},
        )
        assert _field(page, "Memory module", "Capacity")["value"] == shown
    # The last one rounds up to 19 whole digits, more than a stored number holds.
    for bad in ("sixteen", "NaN", "1e30", "999999999999999999.9999995"):
        status, body, _ = await alice.call(
            "PUT",
            f"/api/things/{stick['id']}/fields",
            {"values": [{"field_id": capacity, "value": bad}]},
        )
        assert status == 422 and body["detail"]["code"] == "thing.invalid_number", bad
    status, _body, _ = await alice.call(
        "PUT",
        f"/api/things/{stick['id']}/fields",
        {"values": [{"field_id": capacity, "value": "8"}, {"field_id": capacity, "value": None}]},
    )
    assert status == 422
    cleared = await alice.ok(
        "PUT",
        f"/api/things/{stick['id']}/fields",
        {"values": [{"field_id": capacity, "value": " "}]},
    )
    assert _field(cleared, "Memory module", "Capacity")["value"] is None
    changes = [
        e["payload"]["changes"][0]
        for e in await _events(alice, stick["id"])
        if e["event_type"] == "fields_changed"
    ]
    assert [(x["from"], x["to"]) for x in changes] == [
        ("0.000001", None),
        ("2.5", "0.000001"),
        ("16", "2.5"),
        (None, "16"),
    ]


async def test_dashboard_counts_classes_and_flags_what_is_missing(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    f = c["f"]
    eva = await alice.thing(
        "eva-02",
        class_ids=[c["server"]["id"]],
        field_values=[{"field_id": f["Serial"]["id"], "value": "SN"}],
    )
    await alice.thing("CPU", parent_id=eva["id"], slot_field_id=f["CPU"]["id"])
    done = await alice.thing(
        "eva-03",
        class_ids=[c["server"]["id"]],
        field_values=[{"field_id": f["Serial"]["id"], "value": "SN"}],
    )
    await alice.thing("CPU 2", parent_id=done["id"], slot_field_id=f["CPU"]["id"])
    await alice.thing("PSU 2", parent_id=done["id"], slot_field_id=f["PSU"]["id"])
    await alice.thing("eva-04", class_ids=[c["server"]["id"]], status="gone")
    await alice.thing("Kingston", class_ids=[c["memory"]["id"]])
    await alice.thing("Jacket")

    board = await alice.ok("GET", "/api/dashboard")
    assert board["needs_attention_count"] == 1
    assert [(x["name"], x["missing_required"]) for x in board["needs_attention"]] == [
        ("eva-02", ["PSU"])
    ]
    assert [(x["name"], x["things_count"]) for x in board["classes"]] == [
        ("Server", 3),
        ("Memory module", 1),
    ]
    # A raised minimum on one Thing counts too.
    await alice.ok(
        "PUT", f"/api/things/{done['id']}/slots/{f['GPU']['id']}", {"min": 1, "max": None}
    )
    assert (await alice.ok("GET", "/api/dashboard"))["needs_attention_count"] == 2


async def test_another_workspaces_classes_are_out_of_reach(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    c = await _classes(alice)
    alice_server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    bobs = await bob.thing("bob box")

    assert (await bob.ok("GET", "/api/classes"))["items"] == []
    for method, path, payload in (
        ("GET", f"/api/classes/{c['server']['id']}", None),
        (
            "PUT",
            f"/api/classes/{c['server']['id']}",
            {"name": "Mine", "updated_at": c["server"]["updated_at"]},
        ),
        ("DELETE", f"/api/classes/{c['server']['id']}", None),
        ("POST", f"/api/things/{bobs['id']}/classes", {"class_id": c["server"]["id"]}),
        ("POST", "/api/things", {"name": "x", "class_ids": [c["server"]["id"]]}),
    ):
        status, body, _ = await bob.call(method, path, payload)
        assert status == 404 and body["detail"]["code"] == "class.not_found", (method, path)
    # Bob's own Thing cannot fill Alice's slot, nor point at it.
    status, body, _ = await bob.call(
        "PUT",
        f"/api/things/{bobs['id']}/slot",
        {"slot_field_id": c["f"]["RAM"]["id"]},
    )
    assert status == 422
    status, body, _ = await bob.call(
        "POST",
        "/api/classes",
        {
            "name": "B",
            "fields": [{"name": "x", "type": "item", "accepts_class_ids": [c["memory"]["id"]]}],
        },
    )
    assert status == 404 and body["detail"]["code"] == "class.accepts_class_not_found"
    # Alice's class still stands, applied as before.
    assert (await alice.ok("GET", f"/api/classes/{c['server']['id']}"))["things_count"] == 1
    assert (await alice.ok("GET", f"/api/things/{alice_server['id']}"))["classes"][0][
        "name"
    ] == "Server"


async def test_a_max_below_what_a_thing_holds_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    f = c["f"]
    ram = f["RAM"]["id"]
    eva = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    await alice.ok("PUT", f"/api/things/{eva['id']}/slots/{ram}", {"min": 0, "max": 4})
    for n in (1, 2, 3):
        await alice.thing(f"DIMM {n}", parent_id=eva["id"], slot_field_id=ram)

    # Its own max: not below the 3 it holds; nor back to the class's 2.
    status, body, _ = await alice.call(
        "PUT", f"/api/things/{eva['id']}/slots/{ram}", {"min": 0, "max": 2}
    )
    assert status == 409 and body["detail"]["code"] == "thing.slot_max_below_count"
    assert body["detail"]["params"] == {"field": "RAM", "max": 2, "count": 3}
    status, body, _ = await alice.call("DELETE", f"/api/things/{eva['id']}/slots/{ram}")
    assert status == 409 and body["detail"]["params"] == {"field": "RAM", "max": 2, "count": 3}

    # The class's max may drop below eva-02's 3: eva-02 keeps its own max of 4.
    fields = [
        {"id": f["Serial"]["id"], "name": "Serial", "type": "text", "required": True},
        {"id": f["CPU"]["id"], "name": "CPU", "type": "item", "min": 1, "max": 1},
        {"id": ram, "name": "RAM", "type": "item", "max": 1},
        {"id": f["PSU"]["id"], "name": "PSU", "type": "item", "min": 1},
        {"id": f["GPU"]["id"], "name": "GPU", "type": "item"},
    ]
    await alice.edit_class_ok(
        f"/api/classes/{c['server']['id']}", {"name": "Server", "fields": fields}
    )
    # Not below what a Thing on the class's limits holds.
    plain = await alice.thing("eva-03", class_ids=[c["server"]["id"]])
    for n in (1, 2):
        await alice.thing(f"stick {n}", parent_id=plain["id"])
    first = await alice.thing("stick 0", parent_id=plain["id"], slot_field_id=ram)
    fields[2]["max"] = 2
    await alice.edit_class_ok(
        f"/api/classes/{c['server']['id']}", {"name": "Server", "fields": fields}
    )
    await alice.thing("stick 3", parent_id=plain["id"], slot_field_id=ram)
    fields[2]["max"] = 1
    status, body, _ = await alice.edit_class(
        f"/api/classes/{c['server']['id']}", {"name": "Server", "fields": fields}
    )
    assert status == 409 and body["detail"]["params"] == {"field": "RAM", "max": 1, "count": 2}
    # Taking one out makes room for the lower max.
    await alice.ok("PUT", f"/api/things/{first['id']}/slot", {"slot_field_id": None})
    await alice.edit_class_ok(
        f"/api/classes/{c['server']['id']}", {"name": "Server", "fields": fields}
    )


async def test_a_things_slot_entries_name_the_thing_the_slot_is_of(api_database) -> None:
    # History reads «Fills RAM of eva-02»: every way a Thing goes into or out
    # of a slot records the Thing the slot is of, beside the slot's class.
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    f = c["f"]
    server = await alice.thing("eva-02", class_ids=[c["server"]["id"]])
    holder = {"id": server["id"], "name": "eva-02", "status": "owned"}
    dimm = await alice.thing("Kingston", parent_id=server["id"], class_ids=[c["memory"]["id"]])
    gpu = await alice.thing("RTX", parent_id=server["id"], slot_field_id=f["GPU"]["id"])

    async def latest(thing: dict) -> dict:
        entry = (await _events(alice, thing["id"]))[0]
        assert entry["event_type"] == "slot_changed"
        return entry["payload"]

    def of(payload: dict, side: str) -> tuple:
        slot = payload[side]
        return slot["name"], slot["class"]["name"], slot["parent"]

    # A move within the parent fills a slot, then switches it.
    await alice.ok(
        "POST",
        f"/api/things/{dimm['id']}/move",
        {"parent_id": server["id"], "slot_field_id": f["RAM"]["id"]},
    )
    filled = await latest(dimm)
    assert filled["from"] is None and of(filled, "to") == ("RAM", "Server", holder)
    await alice.ok("PUT", f"/api/things/{dimm['id']}/slot", {"slot_field_id": f["GPU"]["id"]})
    switched = await latest(dimm)
    assert of(switched, "from") == ("RAM", "Server", holder)
    assert of(switched, "to") == ("GPU", "Server", holder)
    await alice.ok("PUT", f"/api/things/{dimm['id']}/slot", {"slot_field_id": None})
    emptied = await latest(dimm)
    assert of(emptied, "from") == ("GPU", "Server", holder) and emptied["to"] is None

    # The slot's field deleted from the class.
    kept = [{"id": f[name]["id"], "name": name, "type": "item"} for name in ("CPU", "RAM", "PSU")]
    serial = {"id": f["Serial"]["id"], "name": "Serial", "type": "text", "required": True}
    await alice.edit_class_ok(
        f"/api/classes/{c['server']['id']}", {"name": "Server", "fields": [serial, *kept]}
    )
    dropped = await latest(gpu)
    assert dropped["reason"] == "field_removed"
    assert of(dropped, "from") == ("GPU", "Server", holder)

    # The slot's class removed from the Thing.
    await alice.ok("PUT", f"/api/things/{dimm['id']}/slot", {"slot_field_id": f["RAM"]["id"]})
    await alice.ok("DELETE", f"/api/things/{server['id']}/classes/{c['server']['id']}")
    unlinked = await latest(dimm)
    assert unlinked["reason"] == "class_removed"
    assert of(unlinked, "from") == ("RAM", "Server", holder)


async def test_history_says_which_slot_parents_are_still_there(api_database) -> None:
    # History links «RAM of eva-02» to eva-02 only while eva-02 is in the
    # workspace: each entry of the page says which of the Things it names a slot
    # of are still there, so the page needs no request of its own per row.
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    gpu = c["f"]["GPU"]["id"]
    rack = await alice.thing("Rack")
    kept = await alice.thing("eva-01", parent_id=rack["id"], class_ids=[c["server"]["id"]])
    gone = await alice.thing("eva-02", parent_id=rack["id"], class_ids=[c["server"]["id"]])
    stays = await alice.thing("RTX 4090", parent_id=kept["id"])
    leaves = await alice.thing("RTX 3090", parent_id=gone["id"])
    for card in (stays, leaves):
        await alice.ok("PUT", f"/api/things/{card['id']}/slot", {"slot_field_id": gpu})
    await alice.ok("DELETE", f"/api/things/{gone['id']}", children="move_to_parent")

    def linkable(events: list[dict]) -> dict[str, list[str]]:
        return {e["event_type"]: e["linkable_thing_ids"] for e in events}

    assert linkable(await _events(alice, stays["id"])) == {
        "slot_changed": [kept["id"]],
        "created": [kept["id"]],
    }
    # Its slot's Thing deleted: named in the entry, linked no more.
    left = await _events(alice, leaves["id"])
    assert left[-1]["event_type"] == "created"
    slot_entry = next(e for e in left if e["event_type"] == "slot_changed")
    assert slot_entry["payload"]["to"]["parent"]["id"] == gone["id"]
    assert all(gone["id"] not in e["linkable_thing_ids"] for e in left)


async def test_history_says_which_installed_things_are_still_there(api_database) -> None:
    # «Installed RTX 4090» and «Took out RTX 4090» on the History of the Thing
    # with the slot link the card to its page only while the card is in the
    # workspace: deleted, its name stays in the entry, linked no more.
    alice = await member(api_database, "alice")
    c = await _classes(alice)
    gpu = c["f"]["GPU"]["id"]
    pc = await alice.thing("eva-01", class_ids=[c["server"]["id"]])
    stays = await alice.thing("RTX 4090", parent_id=pc["id"])
    gone = await alice.thing("RTX 3090", parent_id=pc["id"])
    for card in (gone, stays):
        await alice.ok("PUT", f"/api/things/{card['id']}/slot", {"slot_field_id": gpu})
        await alice.ok("PUT", f"/api/things/{card['id']}/slot", {"slot_field_id": None})
    await alice.ok("DELETE", f"/api/things/{gone['id']}")

    slot_entries = [
        (e["event_type"], e["payload"]["child"]["name"], e["linkable_thing_ids"])
        for e in await _events(alice, pc["id"])
        if e["event_type"] in ("slot_filled", "slot_cleared")
    ]
    assert slot_entries == [
        ("slot_cleared", "RTX 4090", [stays["id"]]),
        ("slot_filled", "RTX 4090", [stays["id"]]),
        ("slot_cleared", "RTX 3090", []),
        ("slot_filled", "RTX 3090", []),
    ]
