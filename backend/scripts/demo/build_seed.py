"""Builds the demo's seed (``seed.json``, docs/demo.md) from the
device list ``zigbee_extract.mjs`` writes, the same file every time.

Device data from zigbee-herdsman-converters (MIT, Copyright (c) 2018 Koen
Kanters): vendor, model, description and what each device exposes. Nothing
from zigbee2mqtt.io's documentation or pictures (GPL-3.0) is used.

    python -I backend/scripts/demo/build_seed.py /tmp/zhc-devices.json backend/scripts/demo/seed.json

Every choice comes from one ``random.Random(SEED)`` over the devices in their
sorted order, so the same converters version gives the same file. Dates are
days before the day the seed is loaded, so what is overdue stays overdue.
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SEED = 1212
HOME = "Home"

# The house: floors and the rooms on them, Things like any other that hold
# the devices (Purchase & warranty switched off: nobody bought a room).
FLOORS = {
    "Ground floor": [
        "Hallway",
        "Living room",
        "Kitchen",
        "Dining room",
        "Guest WC",
        "Utility room",
    ],
    "First floor": ["Landing", "Bedroom", "Kids' room", "Guest room", "Bathroom", "Study"],
    "Basement": ["Workshop", "Storage room", "Boiler room"],
    "Outside": ["Garage", "Patio", "Garden shed", "Greenhouse"],
}
ROOMS = [room for rooms in FLOORS.values() for room in rooms]
LIVING = [
    "Hallway",
    "Living room",
    "Kitchen",
    "Dining room",
    "Landing",
    "Bedroom",
    "Kids' room",
    "Guest room",
    "Bathroom",
    "Study",
]

# Where each kind of device goes.
WHERE = {
    "light": LIVING + ["Garage", "Patio", "Workshop", "Garden shed"],
    "plug": ["Living room", "Kitchen", "Study", "Workshop", "Garage", "Utility room", "Bedroom"],
    "switch": LIVING + ["Garage", "Workshop", "Utility room"],
    "remote": ["Living room", "Bedroom", "Kids' room", "Study", "Dining room", "Guest room"],
    "lock": ["Hallway", "Garage", "Garden shed"],
    "valve": LIVING,
    "water_valve": ["Utility room", "Boiler room", "Kitchen"],
    "cover": ["Living room", "Bedroom", "Kids' room", "Study", "Guest room", "Dining room"],
    "thermostat": ["Hallway", "Living room", "Study", "Bedroom"],
}
SENSOR_WHERE = {
    "Leak": ["Kitchen", "Bathroom", "Utility room", "Boiler room", "Guest WC"],
    "Smoke": ["Hallway", "Kitchen", "Landing", "Garage", "Workshop"],
    "Gas": ["Kitchen", "Boiler room"],
    "Motion": ["Hallway", "Landing", "Garage", "Workshop", "Storage room", "Patio"],
    "Presence": ["Living room", "Study", "Kitchen", "Bathroom"],
    "Contact": ["Hallway", "Kitchen", "Living room", "Bedroom", "Garage", "Garden shed"],
}

# How many of each class the seed holds.
WANT = {
    "sensor": 150,
    "light": 90,
    "plug": 45,
    "switch": 45,
    "remote": 40,
    "valve": 24,
    "cover": 14,
    "thermostat": 8,
    "lock": 8,
}

SENSOR_KINDS = [
    ("Leak", {"water_leak"}),
    ("Smoke", {"smoke"}),
    ("Gas", {"gas", "carbon_monoxide"}),
    ("Air quality", {"co2", "pm25", "voc", "formaldehyd", "voc_index"}),
    ("Presence", {"presence"}),
    ("Motion", {"occupancy"}),
    ("Contact", {"contact"}),
    ("Vibration", {"vibration"}),
    ("Climate", {"temperature", "humidity", "pressure"}),
    ("Light level", {"illuminance", "illuminance_lux"}),
]
SENSOR_NOUN = {
    "Leak": "leak sensor",
    "Smoke": "smoke detector",
    "Gas": "gas detector",
    "Air quality": "air quality sensor",
    "Presence": "presence sensor",
    "Motion": "motion sensor",
    "Contact": "door sensor",
    "Vibration": "vibration sensor",
    "Climate": "climate sensor",
    "Light level": "light sensor",
}
MEASURED = [
    "temperature",
    "humidity",
    "pressure",
    "illuminance",
    "occupancy",
    "presence",
    "contact",
    "water_leak",
    "smoke",
    "gas",
    "co2",
    "pm25",
    "voc",
    "vibration",
    "battery",
]
BATTERIES = ["CR2032", "CR2032", "CR2450", "CR1632", "CR123A", "AAA", "AA"]
SHOPS = ["Smart home webshop", "Electronics store", "Online marketplace", "DIY store"]
# The gone devices that were sold (by their note), to whom and for what
# share of their price: the Sold class records it.
SOLD = {0: ("A buyer on the marketplace", 0.5), 3: ("Marta, a colleague", 0.6)}
PRICES = {
    "sensor": (9, 45),
    "light": (8, 70),
    "plug": (10, 35),
    "switch": (12, 55),
    "remote": (9, 40),
    "valve": (25, 70),
    "cover": (60, 180),
    "thermostat": (40, 120),
    "lock": (90, 260),
}


def names(device: dict) -> set[str]:
    found: set[str] = set()
    for one in device["exposes"]:
        if one.get("name"):
            found.add(one["name"])
        found.update(one.get("features", []))
    return found


def kinds(device: dict) -> set[str]:
    return {one["type"] for one in device["exposes"]}


def battery(device: dict) -> bool:
    return bool({"battery", "battery_low"} & names(device))


def classify(device: dict) -> str | None:
    """The demo class a device belongs to, from what it exposes; None leaves it out."""

    types, found = kinds(device), names(device)
    text = device["description"].lower()
    if "lock" in types:
        return "lock" if battery(device) else None
    if "cover" in types:
        return "cover"
    if "climate" in types:
        if re.search(r"valve|trv|radiator", text):
            return "valve" if battery(device) else None
        return "thermostat"
    if "light" in types:
        return "light"
    if "switch" in types:
        if re.search(r"valve", text):
            return None
        return "plug" if re.search(r"plug|socket|outlet", text) else "switch"
    if "action" in found:
        return "remote" if battery(device) else None
    if battery(device) and sensor_kind(device) is not None:
        return "sensor"
    return None


def sensor_kind(device: dict) -> str | None:
    found = names(device)
    for kind, wanted in SENSOR_KINDS:
        if wanted & found:
            return kind
    return None


def light_noun(device: dict) -> str:
    text = device["description"].lower()
    for word, noun in (
        ("strip", "LED strip"),
        ("spot", "spotlight"),
        ("gu10", "spotlight"),
        ("panel", "ceiling panel"),
        ("ceiling", "ceiling light"),
        ("lamp", "lamp"),
        ("driver", "LED driver"),
        ("controller", "LED controller"),
    ):
        if word in text:
            return noun
    return "bulb"


def colour_temp(device: dict) -> str | None:
    for one in device["exposes"]:
        if one.get("name") == "color_temp" and "min" in one and "max" in one:
            return f"{one['min']}–{one['max']} mired"
    # A light's features name color_temp without its range.
    return "153–500 mired" if "color_temp" in names(device) else None


def actions(device: dict) -> list[str]:
    for one in device["exposes"]:
        if one.get("name") == "action" and one.get("values"):
            return one["values"]
    return []


def channels(device: dict) -> int:
    found = names(device)
    numbered = {name for name in found if re.fullmatch(r"state_(l|left|right|center|\d)\w*", name)}
    return max(1, len(numbered))


def ieee(rng: random.Random) -> str:
    return "0x" + "".join(rng.choice("0123456789abcdef") for _ in range(16))


def firmware(rng: random.Random) -> str:
    return rng.choice(
        [
            f"{rng.randint(1, 3)}.{rng.randint(0, 9)}.{rng.randint(0, 40)}",
            f"0x{rng.randint(0x10000000, 0x2FFFFFFF):08x}",
            f"{rng.randint(2019, 2026)}{rng.randint(1, 12):02d}{rng.randint(1, 28):02d}",
        ]
    )


def build(extract: dict) -> dict:
    rng = random.Random(SEED)
    devices = [one for one in extract["devices"] if one["exposes"]]
    by_class: dict[str, list[dict]] = defaultdict(list)
    for device in devices:
        key = classify(device)
        if key is not None:
            by_class[key].append(device)
    chosen: list[tuple[str, dict]] = []
    for key, count in WANT.items():
        pool = by_class[key]
        # The longest descriptions and models always come: the demo also
        # shows how the pages hold long strings.
        longest = sorted(pool, key=lambda one: (-len(one["description"]), one["model"]))[:2]
        longest += sorted(pool, key=lambda one: (-len(one["model"]), one["model"]))[:1]
        rest = [one for one in pool if one not in longest]
        picked = longest + rng.sample(rest, min(count - len(longest), len(rest)))
        chosen.extend((key, device) for device in picked)

    things: list[dict] = []
    taken: Counter[str] = Counter()

    def unique(name: str) -> str:
        taken[name] += 1
        return name if taken[name] == 1 else f"{name} {taken[name]}"

    # The house.
    unbought = {"purchase_shown": False}
    things.append({"key": "home", "name": HOME, "tags": [], **unbought})
    for floor, rooms in FLOORS.items():
        things.append({"key": floor, "name": floor, "parent": "home", "tags": [], **unbought})
        for room in rooms:
            things.append({"key": room, "name": room, "parent": floor, "tags": [], **unbought})
    things.append(
        {
            "key": "cabinet",
            "name": "Network cabinet",
            "parent": "Study",
            "tags": [],
            **unbought,
            "notes": "Wall cabinet above the desk: router, switch and the home server.",
        }
    )
    things.append(
        {
            "key": "spares",
            "name": "Box of spare Zigbee devices",
            "parent": "Storage room",
            "tags": ["Spare"],
            **unbought,
            "notes": "Devices waiting for a place, and ones taken down while redecorating.",
        }
    )

    vendors = Counter(device["vendor"] for _key, device in chosen)
    top_vendors = sorted(vendor for vendor, n in vendors.most_common(14))

    statuses = ["owned"] * len(chosen)
    order = list(range(len(chosen)))
    rng.shuffle(order)
    for at in order[:7]:
        statuses[at] = "wanted"
    for at in order[7:14]:
        statuses[at] = "gone"
    spare = set(order[14:26])
    gone_notes = [
        "Sold on a marketplace",
        "Stopped pairing after a power cut; recycled",
        "Given to a neighbour",
        "Replaced by a newer model; sold",
        "Broken in a fall; recycled",
        "Returned to the shop",
        "Left behind at the old flat",
    ]

    for index, (key, device) in enumerate(chosen):
        status = statuses[index]
        found = names(device)
        values: dict[str, str] = {
            "IEEE address": ieee(rng),
            "Firmware": firmware(rng),
            "Power source": "Battery" if battery(device) else "Mains",
            "Router": "false" if battery(device) else "true",
            "Exposes": ", ".join(
                sorted({one.get("name") or one["type"] for one in device["exposes"]})
            )[:500],
        }
        bought = rng.randint(40, 1500)
        values["Paired"] = f"-{bought - rng.randint(0, 20)}"
        powered = battery(device)
        if powered:
            values["Battery type"] = (
                rng.choice(BATTERIES)
                if key in ("sensor", "remote")
                else "AA"
                if key in ("lock", "valve", "thermostat")
                else "Built-in"
            )
            values["Batteries"] = str(2 if values["Battery type"] in ("AA", "AAA") else 1)
            # Some changed long ago (the battery rules find them), never
            # before the device was bought.
            changed = rng.choice([45, 90, 150, 200, 260, 320, 400, 480, 600, 760])
            values["Battery changed"] = f"-{min(changed, bought - 5)}"
        if key == "sensor":
            kind = sensor_kind(device) or "Other"
            values["Kind"] = kind
            values["Measures"] = ", ".join(name for name in MEASURED if name in found)
            place = rng.choice(SENSOR_WHERE.get(kind, LIVING))
            noun = SENSOR_NOUN.get(kind, "sensor")
        elif key == "light":
            values["Brightness"] = "true" if "brightness" in found else "false"
            temperature = colour_temp(device)
            if temperature:
                values["Colour temperature"] = temperature
            values["Colour"] = "true" if {"color_xy", "color_hs", "color"} & found else "false"
            values["Effects"] = "true" if "effect" in found else "false"
            place, noun = rng.choice(WHERE["light"]), light_noun(device)
        elif key == "plug":
            values["Measures power"] = "true" if "power" in found else "false"
            values["Energy meter"] = "true" if "energy" in found else "false"
            values["Child lock"] = "true" if "child_lock" in found else "false"
            place, noun = rng.choice(WHERE["plug"]), "smart plug"
        elif key == "switch":
            values["Channels"] = str(channels(device))
            values["Switch measures power"] = "true" if "power" in found else "false"
            place = rng.choice(WHERE["switch"])
            noun = "relay" if "relay" in device["description"].lower() else "wall switch"
        elif key == "remote":
            values["Actions"] = ", ".join(actions(device)[:8])
            values["Action count"] = str(len(actions(device)))
            place, noun = rng.choice(WHERE["remote"]), "remote"
        elif key == "lock":
            values["Auto-lock"] = "true" if {"auto_relock", "auto_lock"} & found else "false"
            values["Keypad"] = "true" if {"pin_code", "users"} & found else "false"
            place = rng.choice(WHERE["lock"])
            noun = {"Hallway": "front door lock", "Garage": "garage door lock"}.get(
                place, "shed lock"
            )
        elif key == "valve":
            values["Valve child lock"] = "true" if "child_lock" in found else "false"
            values["Window detection"] = (
                "true" if {"window_detection", "open_window"} & found else "false"
            )
            place, noun = rng.choice(WHERE["valve"]), "radiator valve"
        elif key == "cover":
            text = device["description"].lower()
            values["Cover kind"] = (
                "Curtain"
                if "curtain" in text
                else "Shutter"
                if "shutter" in text
                else "Blind"
                if "blind" in text
                else "Other"
            )
            values["Tilt"] = "true" if "tilt" in found else "false"
            place, noun = rng.choice(WHERE["cover"]), "blind motor"
        else:
            values["Thermostat child lock"] = "true" if "child_lock" in found else "false"
            values["Schedule"] = (
                "true" if {"schedule", "weekly_schedule", "program"} & found else "false"
            )
            place, noun = rng.choice(WHERE["thermostat"]), "thermostat"

        if status == "wanted":
            # Not here yet: no address, firmware, pairing or battery change.
            for name in ("IEEE address", "Firmware", "Paired", "Battery changed"):
                values.pop(name, None)
        parent = place
        if index in spare:
            parent = "spares"
        if status != "owned":
            parent = None
        name = unique(
            f"{place} {noun}"
            if status == "owned" and index not in spare
            else f"{device['vendor']} {noun}"
        )
        tags = ["Zigbee", "Router" if values["Router"] == "true" else "End device"]
        if device["vendor"] in top_vendors:
            tags.append(device["vendor"])
        if status == "owned" and index not in spare:
            tags.append(f"{place} (room)")
        if index in spare:
            tags.append("Spare")
        if values["Power source"] == "Battery":
            tags.append("Battery")
        low, high = PRICES[key]
        thing = {
            "key": f"d{index}",
            "name": name,
            # Its kind, and beside it what it has whatever its kind: a Zigbee
            # radio, batteries. Each is a block of its own on the page.
            "classes": [key, "zigbee", *(["battery"] if powered else [])],
            "parent": parent,
            "status": status,
            "manufacturer": device["vendor"],
            "model": device["model"],
            "notes": device["description"],
            "tags": tags,
            "fields": values,
        }
        if status != "wanted":
            thing["purchase"] = {
                "days_ago": bought,
                "price": f"{rng.randint(low, high)}.{rng.choice(['00', '49', '90', '95', '99'])}",
                "vendor": rng.choice(SHOPS),
                "warranty_days": rng.choice([365, 730, 730, 1095]),
            }
        if status == "gone":
            note = order.index(index) - 7
            thing["status_note"] = gone_notes[note]
            if note in SOLD:
                # Why it is gone, in an ordinary class of the user's: Sold.
                buyer, share = SOLD[note]
                price = thing["purchase"]["price"]
                thing["classes"].append("sold")
                thing["fields"].update(
                    {
                        "Sold to": buyer,
                        "Sold for": f"{float(price) * share:.2f}",
                        "Sold on": f"-{bought // 3}",
                    }
                )
        if powered and status == "owned":
            plan = rng.random()
            every = rng.choice([6, 12, 12, 18, 24])
            # Where the next change falls: overdue, due soon, or later, but
            # within one period of the last change, which has happened.
            due = rng.choice(
                [days for days in (-40, -12, 9, 21, 60, 120, 200, 300) if days < every * 30 - 10]
            )
            # The changes made so far all fall after the device was bought.
            fits = (bought - 14 + due) // (every * 31)
            if plan < 0.55 and fits >= 1:
                changes = rng.randint(1, min(3, fits))
                thing["battery_series"] = {
                    "every_months": every,
                    "changes": changes,
                    "next_in_days": due,
                }
        if key in ("light", "plug", "switch") and status == "owned" and rng.random() < 0.08:
            thing["maintenance"] = [
                {
                    "title": "Update firmware",
                    "scheduled_in_days": rng.choice([-5, 3, 14, 45]),
                    "notes": "An OTA update is offered; update it outside the evening.",
                }
            ]
        if rng.random() < 0.06 and status == "owned" and index not in spare:
            thing["moved_from"] = rng.choice(ROOMS)
        things.append(thing)

    # Not Zigbee, only where a slot shows it: the home server and what it holds.
    things.extend(
        [
            {
                "key": "server",
                "name": "Home Assistant server",
                "classes": ["server"],
                "parent": "cabinet",
                "manufacturer": "Generic",
                "model": "Fanless mini PC, 4-core x86, 2× USB 3.0, 1× Ethernet",
                "notes": "Runs Home Assistant and the Zigbee network. Back up before every update.",
                "tags": ["Ethernet", "Study (room)"],
                "fields": {"CPU": "4-core x86, 2.0 GHz", "RAM": "16"},
                "purchase": {
                    "days_ago": 1400,
                    "price": "239.00",
                    "vendor": "Electronics store",
                    "warranty_days": 730,
                },
                "maintenance": [
                    {
                        "title": "Back up Home Assistant",
                        "every_months": 1,
                        "changes": 3,
                        "next_in_days": 4,
                    },
                ],
            },
            {
                "key": "dongle",
                "name": "Zigbee USB coordinator",
                "classes": ["coordinator", "zigbee"],
                "parent": "server",
                "slot": "Zigbee coordinator",
                "manufacturer": "Generic",
                "model": "CC2652P USB stick with external antenna",
                "notes": "On a 1 m USB extension cable, away from the server's USB 3.0 ports.",
                "tags": ["Zigbee", "USB", "Study (room)"],
                "fields": {
                    "IEEE address": "0x00124b0029aa1c2e",
                    "Firmware": "20240710",
                    "Power source": "USB",
                    "Router": "true",
                    "Chip": "CC2652P",
                    "Connection": "USB",
                    "Paired": "-1390",
                },
                "purchase": {
                    "days_ago": 1395,
                    "price": "34.90",
                    "vendor": "Online marketplace",
                    "warranty_days": 365,
                },
            },
            {
                "key": "ssd",
                "name": "Server SSD",
                "classes": ["ssd"],
                "parent": "server",
                "slot": "Disk",
                "manufacturer": "Generic",
                "model": "500 GB NVMe SSD",
                "tags": ["Study (room)"],
                "fields": {"Capacity": "500", "Interface": "NVMe", "Endurance": "300"},
                "purchase": {
                    "days_ago": 1400,
                    "price": "49.99",
                    "vendor": "Electronics store",
                    "warranty_days": 1825,
                },
            },
            {
                "key": "old-dongle",
                "name": "Old Zigbee coordinator",
                "classes": ["coordinator", "zigbee"],
                "parent": "spares",
                "manufacturer": "Generic",
                "model": "CC2531 USB stick",
                "notes": "The first coordinator; kept as a sniffer.",
                "tags": ["Zigbee", "USB", "Spare"],
                "fields": {
                    "Chip": "CC2531",
                    "Connection": "USB",
                    "Power source": "USB",
                    "Router": "false",
                },
                "purchase": {
                    "days_ago": 2100,
                    "price": "9.50",
                    "vendor": "Online marketplace",
                    "warranty_days": 365,
                },
            },
        ]
    )

    vendor_tags = [{"name": vendor, "parent": "Vendor"} for vendor in top_vendors]
    room_tags = [
        {"name": f"{room} (room)", "parent": floor}
        for floor, rooms in FLOORS.items()
        for room in rooms
    ]
    tags = [
        {"name": "Protocol", "icon": "📡", "color": "blue"},
        {"name": "Zigbee", "parent": "Protocol", "color": "blue"},
        {"name": "Router", "parent": "Zigbee", "color": "teal"},
        {"name": "End device", "parent": "Zigbee", "color": "teal"},
        {"name": "Ethernet", "parent": "Protocol", "color": "blue"},
        {"name": "USB", "parent": "Protocol", "color": "blue"},
        {"name": "Vendor", "icon": "🏷️", "color": "purple"},
        *vendor_tags,
        {"name": "Room", "icon": "🏠", "color": "green"},
        *[{"name": floor, "parent": "Room", "color": "green"} for floor in FLOORS],
        *room_tags,
        {"name": "Battery", "icon": "🔋", "color": "orange"},
        {"name": "Spare", "icon": "📦", "color": "grey"},
    ]

    wanted = [thing["key"] for thing in things if thing.get("status") == "wanted"]
    christmas = [
        thing["key"]
        for thing in things
        if "light" in thing.get("classes", []) and thing.get("status") == "owned"
    ][:5]
    return {
        "about": (
            "The demo's seed, built by backend/scripts/demo/build_seed.py. Device data "
            "(vendor, model, description, exposes) from zigbee-herdsman-converters "
            f"{extract['version']}, MIT, {extract['copyright']}: {extract['url']}"
        ),
        "source": {
            "name": extract["source"],
            "version": extract["version"],
            "license": extract["license"],
            "copyright": extract["copyright"],
            "url": extract["url"],
        },
        "seed": SEED,
        "workspace": {"name": HOME, "currency": "EUR"},
        "tags": tags,
        "classes": CLASSES,
        "things": things,
        "rules": [
            {
                "name": "Batteries older than 18 months",
                "q": "battery_powered.battery_changed<-18m",
                "muted": False,
            },
            {
                "name": "Remote batteries older than 2 years",
                "q": "class:remote battery_powered.battery_changed<-24m",
                "muted": True,
            },
        ],
        "lists": [
            {
                "name": "Wishlist",
                "kind": "static",
                "view": "cards",
                "description": "Devices to try next. Reserve one if you'd like to give it.",
                "items": wanted,
                "share": True,
            },
            {
                "name": "Christmas lights",
                "kind": "static",
                "view": "rows",
                "description": "Up in December, down in January.",
                "items": christmas,
                "notes": {christmas[0]: "Goes on the tree"} if christmas else {},
            },
            {
                "name": "Battery devices",
                "kind": "dynamic",
                "view": "table",
                "q": "class:battery_powered",
                "columns": [
                    "name",
                    "place",
                    "battery_powered.battery_type",
                    "battery_powered.battery_changed",
                ],
            },
            {"name": "Lights", "kind": "dynamic", "view": "cards", "q": "class:light"},
            {
                "name": "Water leak sensors",
                "kind": "dynamic",
                "view": "rows",
                "q": "sensor.kind=Leak",
            },
            {"name": "Spares", "kind": "dynamic", "view": "rows", "q": "tag:spare"},
        ],
        "label_templates": [
            {
                "name": "Device QR",
                "size": "12x40",
                "items": [
                    {"qrcode": {"x": 0, "y": 0, "size": 12}},
                    {"text": "{name}", "x": 13, "y": 1},
                ],
            },
            {
                "name": "Room device",
                "size": "25x50",
                "items": [
                    {"qrcode": {"x": 1, "y": 1, "size": 22}},
                    {"text": "{name}", "x": 25, "y": 2},
                    {"text": "{place}", "x": 25, "y": 12},
                ],
            },
        ],
    }


def _bool(name: str) -> dict:
    return {"name": name, "type": "boolean"}


# A class is a kind of Thing (Sensor, Light, Radiator valve) or a property
# any kind may have (Zigbee device, Battery powered); a Thing carries its kind
# and its properties side by side. Only a real "is a kind of" extends a class:
# an SSD is Storage, so the server's Disk slot, which accepts Storage, takes it.
CLASSES = [
    {
        "key": "zigbee",
        "name": "Zigbee device",
        "description": "Everything on the Zigbee network: its address, firmware and power.",
        "fields": [
            {"name": "IEEE address", "type": "text"},
            {"name": "Firmware", "type": "text"},
            {"name": "Power source", "type": "choice", "options": ["Battery", "Mains", "USB"]},
            _bool("Router"),
            {"name": "Exposes", "type": "text"},
            {"name": "Paired", "type": "date"},
        ],
    },
    {
        "key": "battery",
        "name": "Battery powered",
        "description": "Runs on batteries: which ones, and when they were last changed.",
        "fields": [
            {
                "name": "Battery type",
                "type": "choice",
                "options": ["CR2032", "CR2450", "CR1632", "CR123A", "AAA", "AA", "Built-in"],
            },
            {"name": "Batteries", "type": "number"},
            {"name": "Battery changed", "type": "date"},
        ],
    },
    {
        "key": "sensor",
        "name": "Sensor",
        "fields": [
            {
                "name": "Kind",
                "type": "choice",
                "options": [kind for kind, _names in SENSOR_KINDS] + ["Other"],
            },
            {"name": "Measures", "type": "text"},
        ],
    },
    {
        "key": "remote",
        "name": "Remote",
        "fields": [{"name": "Actions", "type": "text"}, {"name": "Action count", "type": "number"}],
    },
    {
        "key": "lock",
        "name": "Lock",
        "fields": [_bool("Auto-lock"), _bool("Keypad")],
    },
    {
        "key": "valve",
        "name": "Radiator valve",
        "fields": [_bool("Valve child lock"), _bool("Window detection")],
    },
    {
        "key": "light",
        "name": "Light",
        "fields": [
            _bool("Brightness"),
            {"name": "Colour temperature", "type": "text"},
            _bool("Colour"),
            _bool("Effects"),
        ],
    },
    {
        "key": "plug",
        "name": "Smart plug",
        "fields": [_bool("Measures power"), _bool("Energy meter"), _bool("Child lock")],
    },
    {
        "key": "switch",
        "name": "Switch",
        "fields": [{"name": "Channels", "type": "number"}, _bool("Switch measures power")],
    },
    {
        "key": "cover",
        "name": "Cover",
        "fields": [
            {
                "name": "Cover kind",
                "type": "choice",
                "options": ["Blind", "Curtain", "Shutter", "Other"],
            },
            _bool("Tilt"),
        ],
    },
    {
        "key": "thermostat",
        "name": "Thermostat",
        "fields": [_bool("Thermostat child lock"), _bool("Schedule")],
    },
    {
        "key": "sold",
        "name": "Sold",
        "description": "Who bought it from us, for how much and when.",
        "fields": [
            {"name": "Sold to", "type": "text"},
            {"name": "Sold for", "type": "number", "unit": "EUR"},
            {"name": "Sold on", "type": "date"},
        ],
    },
    {
        "key": "coordinator",
        "name": "Zigbee coordinator",
        "description": "The radio the Zigbee network runs through.",
        "fields": [
            {"name": "Chip", "type": "text"},
            {"name": "Connection", "type": "choice", "options": ["USB", "Ethernet", "Wi-Fi"]},
        ],
    },
    {
        "key": "storage",
        "name": "Storage",
        "fields": [
            {"name": "Capacity", "type": "number", "unit": "GB"},
            {"name": "Interface", "type": "choice", "options": ["SATA", "NVMe", "USB"]},
        ],
    },
    {
        "key": "ssd",
        "name": "SSD",
        "parent": "storage",
        "fields": [{"name": "Endurance", "type": "number", "unit": "TBW"}],
    },
    {
        "key": "server",
        "name": "Home server",
        "description": "A computer that runs the house: a Zigbee coordinator and a disk in its slots.",
        "fields": [
            {"name": "CPU", "type": "text"},
            {"name": "RAM", "type": "number", "unit": "GB"},
            {
                "name": "Zigbee coordinator",
                "type": "item",
                "min": 1,
                "max": 1,
                "accepts": ["coordinator"],
            },
            {"name": "Disk", "type": "item", "min": 1, "max": 2, "accepts": ["storage"]},
        ],
    },
]


def main(argv: list[str]) -> None:
    extract = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    seed = build(extract)
    Path(argv[2]).write_text(
        json.dumps(seed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main(sys.argv)
