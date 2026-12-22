"""Reset a public demo to its seed (docs/demo.md).

    python -m scripts.demo_reset

Refuses unless ``THING_DEMO=1``, and refuses a database with any account but
the demo's, so it can never wipe a real instance. Then, in this order: every
row of the app's tables is deleted (the demo's sessions too: visitors sign in
again), the shared account (``demo``) is made with its personal workspace and
a one-time password, and ``scripts/demo/seed.json`` is loaded through the
app's own API, in process, as a visitor's browser would send it, so every
rule the app checks holds for the seed too. The history is spread back over
the months the seed says the Things were bought in, and only then does the
account take its public password: nobody signs in to a half-loaded demo, and
one whose load failed stays closed until the next reset. Running it again
gives the same data, dated from the day it runs.

Each device gets its picture from the cache ``scripts.demo_photos`` filled
once (``THING_DEMO_PHOTOS_DIR``), added on the server's side through the
app's ``add_photo`` (decoded, thumbnailed and recorded as an upload's is;
uploads themselves stay off in a demo); the reset itself never fetches, a
device whose picture is not cached has none, and a cached file the decoder
refuses is skipped with a line on stderr. With the file store below its
disk reserve the seed loads without pictures. The previous reset's stored
pictures are removed with their rows.

Device data from zigbee-herdsman-converters (MIT, Copyright (c) 2018 Koen
Kanters); device pictures from zigbee2mqtt.io; see ``scripts/demo/NOTICE``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import secrets
import sys
from calendar import monthrange
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID

SEED_PATH = Path(__file__).resolve().parent / "demo" / "seed.json"


class DemoResetRefused(RuntimeError):
    """The database is not a demo's: nothing was changed."""


def refuse_unless_demo() -> None:
    from app import config

    if not config.THING_DEMO:
        raise DemoResetRefused(
            "THING_DEMO is not 1: this is no demo instance, and its data stays as it is"
        )


async def _refuse_other_accounts(db) -> None:
    from sqlalchemy import func, select

    from app import config
    from db.models import User

    others = await db.scalar(
        select(func.count())
        .select_from(User)
        .where(func.lower(User.username) != config.THING_DEMO_USERNAME)
    )
    if others:
        raise DemoResetRefused(
            f"this database has {others} account(s) besides {config.THING_DEMO_USERNAME!r}: "
            "it is no demo's, and its data stays as it is"
        )


def _months_back(day: date, months: int) -> date:
    month = day.month - 1 - months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


@dataclass
class _Loader:
    client: Any
    today: date
    ids: dict[str, str] = field(default_factory=dict)
    class_ids: dict[str, str] = field(default_factory=dict)
    class_fields: dict[str, dict[str, tuple[str, str]]] = field(default_factory=dict)
    bought: dict[str, int] = field(default_factory=dict)
    # The device's cached picture, added to the Thing just made (model, id).
    photo: Callable[[str, str], Awaitable[None]] | None = None
    # A list's public link, made on the server's side: the demo refuses it.
    share: Callable[[str], Awaitable[None]] | None = None

    async def send(self, method: str, path: str, body: Any = None) -> Any:
        response = await self.client.request(method, path, json=body)
        if response.status_code >= 300:
            raise RuntimeError(f"{method} {path}: {response.status_code} {response.text[:500]}")
        return response.json() if response.content else None

    def day(self, days: int) -> str:
        return (self.today + timedelta(days=days)).isoformat()

    async def classes(self, classes: list[dict]) -> None:
        for one in classes:
            fields = [
                {
                    key: value
                    for key, value in {
                        "name": spec["name"],
                        "type": spec["type"],
                        "unit": spec.get("unit"),
                        "options": spec.get("options", []),
                        "min": spec.get("min", 0),
                        "max": spec.get("max"),
                        "accepts_class_ids": [
                            self.class_ids[key] for key in spec.get("accepts", [])
                        ],
                    }.items()
                    if value is not None
                }
                for spec in one["fields"]
            ]
            made = await self.send(
                "POST",
                "/api/classes",
                {
                    "name": one["name"],
                    "description": one.get("description"),
                    "parent_id": self.class_ids.get(one.get("parent", "")),
                    "fields": fields,
                },
            )
            self.class_ids[one["key"]] = made["id"]
            own = {item["name"]: (item["id"], item["type"]) for item in made["fields"]}
            inherited = self.class_fields.get(one.get("parent", ""), {})
            self.class_fields[one["key"]] = {**inherited, **own}

    async def tags(self, tags: list[dict]) -> None:
        tag_ids: dict[str, str] = {}
        for one in tags:
            made = await self.send(
                "POST",
                "/api/things/tags",
                {
                    "name": one["name"],
                    "parent_id": tag_ids.get(one.get("parent", "")),
                    "icon": one.get("icon"),
                    "color": one.get("color"),
                },
            )
            tag_ids[one["name"]] = made["id"]

    def fields(self, thing: dict) -> dict[str, tuple[str, str]]:
        """The fields of every class the Thing carries (its kind beside its
        properties: Zigbee device, Battery powered), by name."""

        out: dict[str, tuple[str, str]] = {}
        for key in thing.get("classes", []):
            out.update(self.class_fields[key])
        return out

    def values(self, thing: dict) -> list[dict]:
        fields = self.fields(thing)
        values = dict(thing.get("fields", {}))
        series = thing.get("battery_series")
        if series and "Battery changed" in fields:
            values["Battery changed"] = self._last_change(series).isoformat()
        out = []
        for name, value in values.items():
            field_id, kind = fields[name]
            if kind == "date" and value.startswith("-"):
                value = self.day(int(value))
            out.append({"field_id": field_id, "value": value})
        return out

    def _last_change(self, series: dict) -> date:
        due = self.today + timedelta(days=series["next_in_days"])
        return _months_back(due, series.get("every_months", 12))

    async def thing(self, thing: dict) -> None:
        parent = thing.get("moved_from") or thing.get("parent")
        body: dict[str, Any] = {
            "name": thing["name"],
            "parent_id": self.ids[parent] if parent else None,
            "tags": thing.get("tags", []),
            "status": "wanted" if thing.get("status") == "wanted" else "owned",
            "class_ids": [self.class_ids[key] for key in thing.get("classes", [])],
        }
        for key in ("manufacturer", "model", "notes"):
            if thing.get(key):
                body[key] = thing[key]
        if "purchase_shown" in thing:
            body["purchase_shown"] = thing["purchase_shown"]
        if thing.get("classes"):
            body["field_values"] = self.values(thing)
        if thing.get("slot"):
            body["slot_field_id"] = self.fields(self._things[thing["parent"]])[thing["slot"]][0]
        purchase = thing.get("purchase")
        if purchase:
            body.update(
                purchased_at=self.day(-purchase["days_ago"]),
                price=purchase["price"],
                currency="EUR",
                vendor=purchase["vendor"],
                warranty_until=self.day(purchase["warranty_days"] - purchase["days_ago"]),
            )
            self.bought[thing["key"]] = purchase["days_ago"]
        made = await self.send("POST", "/api/things", body)
        self.ids[thing["key"]] = made["id"]
        if self.photo and thing.get("model"):
            await self.photo(thing["model"], made["id"])
        if thing.get("moved_from"):
            target = thing.get("parent")
            await self.send(
                "POST", f"/api/things/{made['id']}/move", {"parent_id": self.ids.get(target)}
            )
        if thing.get("status") == "gone":
            await self.send(
                "PATCH",
                f"/api/things/{made['id']}",
                {"status": "gone", "status_note": thing.get("status_note")},
            )
        series = thing.get("battery_series")
        if series:
            await self.series(made["id"], "Change batteries", series)
        for entry in thing.get("maintenance", []):
            if "every_months" in entry:
                await self.series(made["id"], entry["title"], entry)
            else:
                await self.send(
                    "POST",
                    f"/api/things/{made['id']}/maintenance",
                    {
                        "title": entry["title"],
                        "notes": entry.get("notes"),
                        "scheduled_on": self.day(entry["scheduled_in_days"]),
                    },
                )

    async def series(self, thing_id: str, title: str, plan: dict) -> None:
        every = plan["every_months"]
        due = self.today + timedelta(days=plan["next_in_days"])
        done = [_months_back(due, every * step) for step in range(plan["changes"], 0, -1)]
        entry = await self.send(
            "POST",
            f"/api/things/{thing_id}/maintenance",
            {
                "title": title,
                "scheduled_on": done[0].isoformat(),
                "repeat": {"every": every, "unit": "month", "anchor": "done"},
            },
        )
        for day in done:
            answer = await self.send(
                "POST",
                f"/api/things/{thing_id}/maintenance/{entry['id']}/done",
                {"done_on": day.isoformat()},
            )
            entry = answer["next"]

    async def load(self, seed: dict) -> None:
        self._things = {thing["key"]: thing for thing in seed["things"]}
        me = await self.send("GET", "/api/auth/me")
        workspace_id = me["workspaces"][0]["id"]
        await self.send(
            "PATCH", f"/api/workspaces/{workspace_id}", {"name": seed["workspace"]["name"]}
        )
        await self.send("PUT", "/api/settings", {"default_currency": seed["workspace"]["currency"]})
        await self.tags(seed["tags"])
        await self.classes(seed["classes"])
        for thing in seed["things"]:
            await self.thing(thing)
        for rule in seed["rules"]:
            await self.send("POST", "/api/maintenance/rules", rule)
        for one in seed["lists"]:
            body = {
                key: one[key]
                for key in ("name", "kind", "view", "description", "q", "columns")
                if key in one
            }
            made = await self.send("POST", "/api/lists", body)
            for key in one.get("items", []):
                await self.send(
                    "POST",
                    f"/api/lists/{made['id']}/items",
                    {"thing_id": self.ids[key], "note": one.get("notes", {}).get(key)},
                )
            if one.get("share") and self.share is not None:
                await self.share(made["id"])
        for template in seed["label_templates"]:
            await self.send("POST", "/api/label-templates", {"definition": template})


async def _wipe_and_make_account(sessions, password: str, store) -> tuple[Any, UUID]:
    """Every row deleted, the stored files of the photos among them too, and
    the demo's account made with ``password``, a one-time one: nobody signs
    in to it while the seed is still loading. The account's id and its
    workspace's."""

    from inator_backend_kit.security import hash_password
    from sqlalchemy import select

    import db.models  # every table on Base.metadata
    from app import config
    from app.transport.dependencies import provision_personal_workspace
    from db.base import Base
    from db.models import ThingFile, User

    async with sessions() as db:
        await _refuse_other_accounts(db)
        stored = (await db.execute(select(ThingFile.workspace_id, ThingFile.id))).all()
        for table in reversed(Base.metadata.sorted_tables):
            if table.name != "kit_settings":
                await db.execute(table.delete())
        user = User(
            username=config.THING_DEMO_USERNAME,
            password_hash=hash_password(password),
        )
        db.add(user)
        await db.flush()
        workspace = await provision_personal_workspace(user, db, starter_classes=False)
        await db.commit()
        ids = (user.id, workspace.id)
    # Once the rows are gone: a failed unlink leaves a file, never a row without one.
    for workspace_id, file_id in stored:
        store.remove(workspace_id, file_id)
    for workspace_id in {workspace_id for workspace_id, _file_id in stored}:
        with contextlib.suppress(OSError):
            (Path(store.root) / workspace_id.hex).rmdir()
    return ids


@dataclass
class _Photos:
    """Adds a model's cached picture to a Thing, as an uploaded photo is
    added (``add_photo``) but on the server's side; nothing when none is
    cached. Never a request: only the cache is read."""

    sessions: Any
    store: Any
    cache: Path
    account: tuple[Any, UUID]
    count: int = 0

    async def __call__(self, model: str, thing_id: str) -> None:
        from inator_backend_kit.context import OperationContext

        from app.application.errors import InvalidInputError
        from app.application.files import commands
        from app.transport.dependencies import get_file_limits, mutation_uow_factory
        from scripts.demo_photos import cached, image_name, upload_name

        data = cached(self.cache, model)
        if data is None:
            return
        async with self.sessions() as db:
            try:
                await commands.add_photo(
                    UUID(thing_id),
                    commands.Upload(file_name=upload_name(model, data), data=data),
                    OperationContext(actor_id=self.account[0], workspace_id=self.account[1]),
                    db,
                    mutation_uow_factory(db),
                    self.store,
                    get_file_limits(),
                )
            except InvalidInputError as refused:
                # One bad file in the cache must not keep the demo closed.
                print(
                    f"demo reset: skipped the cached picture {image_name(model)}: {refused}",
                    file=sys.stderr,
                )
                return
        self.count += 1


async def _open_to_visitors(sessions) -> None:
    """The public password on the demo's account, once the seed is in; the
    loader's own sign-in ends."""

    from inator_backend_kit.security import hash_password
    from sqlalchemy import delete, update

    from app import config
    from db.models import BrowserSession, User

    async with sessions() as db:
        await db.execute(delete(BrowserSession))
        await db.execute(
            update(User)
            .where(User.username == config.THING_DEMO_USERNAME)
            .values(password_hash=hash_password(config.THING_DEMO_PASSWORD))
        )
        await db.commit()


async def _date_history(sessions, loader: _Loader, now: datetime) -> None:
    """Each Thing's history from the day it was bought: its first entry then,
    the others spread out until yesterday; what a done date names, on it."""

    from sqlalchemy import select, update

    from db.models import Thing, ThingEvent

    async with sessions() as db:
        for key, raw_id in loader.ids.items():
            thing_id = UUID(raw_id)
            days = loader.bought.get(key, 1600 if key in ("home",) else 1500)
            start = datetime.combine(now.date() - timedelta(days=days), time(18, 30), UTC)
            events = (
                await db.execute(
                    select(ThingEvent.id, ThingEvent.payload)
                    .where(ThingEvent.thing_id == thing_id)
                    .order_by(ThingEvent.created_at, ThingEvent.id)
                )
            ).all()
            span = (now - timedelta(days=1)) - start
            last = start
            for index, (event_id, payload) in enumerate(events):
                at = start + span * index / max(len(events), 1)
                done_on = (payload or {}).get("done_on")
                if isinstance(done_on, str):
                    at = datetime.combine(date.fromisoformat(done_on), time(19, 0), UTC)
                await db.execute(
                    update(ThingEvent).where(ThingEvent.id == event_id).values(created_at=at)
                )
                last = max(last, at)
            await db.execute(
                update(Thing).where(Thing.id == thing_id).values(created_at=start, updated_at=last)
            )
        await db.commit()


async def reset(
    seed_path: Path = SEED_PATH,
    *,
    now: datetime | None = None,
    photos: Path | None = None,
    store=None,
) -> dict[str, int]:
    """Wipe the demo and load its seed, each device with its picture from
    the cache ``photos`` (``THING_DEMO_PHOTOS_DIR``) when it is there; the
    counts of what was loaded."""

    refuse_unless_demo()
    import httpx

    from app import config
    from app.infrastructure.file_store import get_file_store
    from app.main import app
    from db.session import get_session
    from scripts.demo_photos import photos_dir

    sessions = get_session()
    now = now or datetime.now(UTC)
    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    # Until the seed is in, the account answers to a password nobody knows:
    # a visitor can neither sign in nor write into a half-loaded workspace,
    # and a load that fails leaves it closed until the next reset.
    loading_password = secrets.token_urlsafe(24)
    store = store if store is not None else get_file_store()
    photos = photos if photos is not None else photos_dir()
    account = await _wipe_and_make_account(sessions, loading_password, store)

    origin = config_origin()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url=origin, headers={"origin": origin}, timeout=60
    ) as client:
        signed_in = await client.post(
            "/api/auth/login",
            json={"username": config.THING_DEMO_USERNAME, "password": loading_password},
        )
        signed_in.raise_for_status()
        client.headers["authorization"] = f"Bearer {signed_in.json()['access_token']}"
        loader = _Loader(
            client,
            now.date(),
            photo=_Photos(sessions, store, photos, account) if _room_for(photos, store) else None,
            share=partial(_share, sessions, account),
        )
        await loader.load(seed)
    await _date_history(sessions, loader, now)
    await _open_to_visitors(sessions)
    things = seed["things"]
    return {
        "things": len(things),
        "classes": len(seed["classes"]),
        "tags": len(seed["tags"]),
        "lists": len(seed["lists"]),
        "photos": loader.photo.count if isinstance(loader.photo, _Photos) else 0,
    }


async def _share(sessions, account: tuple[Any, UUID], list_id: str) -> None:
    """Turns the list's public link on, as its owner does anywhere else."""

    from inator_backend_kit.context import OperationContext

    from app.application.lists import shares
    from app.transport.dependencies import SECURITY, mutation_uow_factory

    owner = OperationContext(actor_id=account[0], workspace_id=account[1], role="owner")
    async with sessions() as db:
        await shares.share_on(UUID(list_id), owner, db, mutation_uow_factory(db), SECURITY.secret)


def _room_for(photos: Path | None, store) -> bool:
    """Pictures to add and room for them: the store's disk reserve, checked
    once (an upload checks it before each file); below it, none are added."""

    from inator_backend_kit import InsufficientStorageError

    if not photos:
        return False
    try:
        store.check_free_space()
    except InsufficientStorageError:
        print("demo reset: the file store is below its disk reserve; no pictures", file=sys.stderr)
        return False
    return True


def config_origin() -> str:
    import os

    return os.environ["BROWSER_SESSION_PUBLIC_ORIGIN"].rstrip("/")


def main() -> int:
    try:
        counts = asyncio.run(reset())
    except DemoResetRefused as refused:
        print(f"demo reset refused: {refused}", file=sys.stderr)
        return 2
    print("demo reset: " + ", ".join(f"{value} {key}" for key, value in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
