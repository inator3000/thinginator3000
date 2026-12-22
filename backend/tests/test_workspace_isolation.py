"""No route lets one workspace reach another workspace's Things.

backend-kit's probe runner walks the served OpenAPI document and calls every
route that takes an id as workspace A with workspace B's ids. B holds a twin
of every entity a route can name, so a route that leaks B's row, tells B's id
apart from one that never existed, or lets A change it turns this red; so
does a new id-taking route nobody seeded a twin for. The id-free lists
(things, tags, places, dashboard) must carry none of B's names or ids.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from inator_backend_kit import uuid7
from inator_backend_kit.workspace_testing import (
    ProbeClient,
    ProbeRequest,
    RouteIds,
    asgi_probe_client,
    find_unscoped_workspace_tables,
    run_cross_workspace_probes,
)

from app.application.dashboard.definitions import definition_digest
from app.contracts.dashboard import DashboardDefinition
from db.base import Base
from db.models import (
    ListItem,
    ListReservation,
    Notification,
    Thing,
    User,
    Workspace,
    WorkspaceMembership,
)
from tests.databases import fresh_database
from tests.files_support import PDF, image_bytes, upload
from tests.homebox_support import entity, homebox_zip, run_queued_import, upload_export
from tests.invites_support import admins_invite

# Tables with a workspace column that the kit's auth layer scopes itself.
GLOBAL_TABLES = {
    "workspace_memberships": "kit auth: who belongs to a workspace, read before any scope",
    "api_tokens": "kit auth: a token names the workspace it was minted for",
    "workspace_invites": (
        "workspace management: an invite is found by its code from outside its workspace; "
        "every route by workspace_id checks the caller's membership first"
    ),
    "maintenance_notice_state": (
        "the maintenance digest job's own bookkeeping, across workspaces outside any request; "
        "no route reads or writes it"
    ),
    "workspace_avatars": (
        "workspace management: the workspace's own picture (backend-kit workspace_avatars), "
        "keyed by workspace_id, read for every workspace of the caller on /auth/me; every route "
        "by workspace_id checks the caller's membership (and role, to change it) first"
    ),
    "notifications": (
        "an account's inbox across its workspaces (backend-kit's notifications routes filter by "
        "the caller's account, another account's id is a 404); workspace_id only says where its "
        "link opens"
    ),
}

PUBLIC = urlsplit(os.environ["BROWSER_SESSION_PUBLIC_ORIGIN"])
PASSWORD = "isolation-probe-password-1"


def test_every_workspace_table_is_scoped() -> None:
    assert find_unscoped_workspace_tables(Base, global_tables=GLOBAL_TABLES) == []


def _client(headers: dict[str, str]) -> ProbeClient:
    from app.main import app

    return asgi_probe_client(
        app,
        headers={"origin": f"{PUBLIC.scheme}://{PUBLIC.netloc}", **headers},
        host=PUBLIC.netloc,
        scheme=PUBLIC.scheme,
    )


ADMIN_USER_ROUTES = (
    "PATCH /api/admin/users/{user_id}",
    "DELETE /api/admin/users/{user_id}",
    *(
        f"POST /api/admin/users/{{user_id}}/{action}"
        for action in ("disable", "enable", "password-reset")
    ),
)
# Read with a public link's token, not with a workspace or an account.
PUBLIC_LIST_ROUTES = (
    "GET /api/public/lists/{token}",
    "GET /api/public/lists/{token}/photos/{photo_id}",
    "GET /api/public/lists/{token}/photos/{photo_id}/large",
    "PUT /api/public/lists/{token}/reservations/{ref}",
    "DELETE /api/public/lists/{token}/reservations/{ref}",
    "POST /api/public/lists/{token}/restore",
)


# Single sign-on (backend-kit's oidc routes): the instance's provider and the
# caller's own identities, no workspace row. The kit's tests hold that nobody
# unlinks another account's identity or links one that belongs to another.
SSO_ROUTES = {
    "GET /api/auth/oidc/{slug}/start": "starts a sign-in at the instance's provider: no workspace",
    "GET /api/auth/oidc/{slug}/callback": "the provider's redirect back: no workspace",
    "POST /api/auth/oidc/{slug}/link": "links the caller's own account: no workspace",
    "POST /api/auth/oidc/{slug}/backchannel-logout": (
        "the provider ends sign-in sessions it names (server to server): no workspace"
    ),
    "POST /api/auth/identities/{identity_id}/unlink": (
        "the caller's own identity, not a workspace row (the kit refuses another's with 404)"
    ),
    "POST /api/auth/password/remove": "removes the caller's own password: no id",
    "POST /api/admin/sso/test": "checks the configured provider's discovery document, admin-only: no workspace row",
}


# An account's picture: not a workspace row. Who may see it (its owner, the
# admin, anyone sharing a workspace) is test_avatars_api's.
AVATAR_ROUTES = {
    "GET /api/avatars/{user_id}/{version}": (
        "an account's picture, not a workspace row; test_avatars_api covers who may see it"
    ),
}


# A workspace's picture (backend-kit workspace_avatars): a route by
# workspace_id that refuses a non-member before anything else.
# test_workspace_avatars_api holds both refusals.
WORKSPACE_AVATAR_ROUTES = {
    "PUT /api/workspaces/{workspace_id}/avatar": (
        "a multipart upload the runner cannot send; test_workspace_avatars_api: another "
        "workspace's id is 404 workspace_not_found before the upload is read"
    ),
    "GET /api/workspaces/{workspace_id}/avatar/{version}": (
        "the version is the picture's digest, which the runner cannot know; "
        "test_workspace_avatars_api: a non-member is 404 avatar.not_found"
    ),
}


# The caller's own browsers (backend-kit's push device list): an account's,
# not a workspace row, so B's workspace ids name none of them, and the push
# store keeps its own sessions, not the probe's database (as the other push
# routes above). test_push_devices holds that one account lists only its own
# devices and cannot rename, remove or test another's (404, nothing sent).
PUSH_DEVICE_ROUTES = {
    route: "the caller's own browser, not a workspace row; test_push_devices covers another account's"
    for route in (
        "GET /api/push/devices",
        "PATCH /api/push/devices/{device_id}",
        "DELETE /api/push/devices/{device_id}",
        "POST /api/push/devices/{device_id}/test",
    )
}


# The caller's own sign-ins (backend-kit's /auth/sessions): an account's
# browser sessions, not a workspace row, so B's workspace ids name none of
# them. test_sessions holds that another account's session id is 404 and stays
# signed in, and that "Sign out all other sessions" ends only the caller's own.
BROWSER_SESSION_ROUTES = {
    route: "the caller's own sign-in, not a workspace row; test_sessions covers another account's"
    for route in (
        "DELETE /api/auth/sessions/{session_id}",
        "POST /api/auth/sessions/revoke-others",
    )
}


# Writes that name no workspace row: nothing for the probe runner to send B's ids in.
NO_ID_ROUTES = {
    **{
        route: "the caller's own sign-in, session or profile (backend-kit's auth routes): no id"
        for route in (
            "POST /api/auth/login",
            "POST /api/auth/logout",
            "PATCH /api/auth/me",
            "POST /api/auth/password",
            "POST /api/auth/password-reset",
            "POST /api/auth/refresh",
            "POST /api/auth/register",
            "POST /api/auth/revoke-all",
        )
    },
    "PUT /api/account/maintenance-digest": "the caller's own digest setting: no id",
    **{
        route: (
            "a classes file names classes and fields by key, never by id: the import "
            "reads and writes the caller's workspace only (test_class_files: an id in "
            "a file is refused, another workspace's classes stay out)"
        )
        for route in ("POST /api/classes/import/preview", "POST /api/classes/import")
    },
    "PUT /api/auth/avatar": "the caller's own picture (backend-kit avatars): no id",
    "DELETE /api/auth/avatar": "the caller's own picture (backend-kit avatars): no id",
    "PATCH /api/auth/preferences": "the caller's own date and time preferences (backend-kit preferences): no id",
    "PUT /api/notifications/preferences": (
        "the caller's own events, channels, quiet hours and ntfy topic (backend-kit): no id"
    ),
    **{
        route: "the caller's own browsers (backend-kit's push routes): an endpoint, no workspace row"
        for route in (
            "POST /api/push/subscribe",
            "POST /api/push/unsubscribe",
            "POST /api/push/test",
        )
    },
    "POST /api/notifications/ntfy/test": (
        "a test message to the caller's own saved ntfy topic (backend-kit): no id, no body"
    ),
    "POST /api/notifications/read-all": (
        "answers 200 with what it marked, another account's notification in up_to as a "
        "never-existing one (0), so no refusal status for the probe to read; backend-kit's "
        "test_read_all_up_to_another_accounts_notification_marks_nothing covers it"
    ),
    "PATCH /api/admin/settings": "installation settings, admin-only: no workspace row",
    "POST /api/invites": "an installation invite, admin-only: no workspace row",
    "POST /api/workspaces": "creates a workspace of the caller's: no id",
    "POST /api/tokens": "mints the caller's token in the header's workspace: no id in the body",
    "PUT /api/settings": "the header's workspace's settings: no id in the body",
    "DELETE /api/scan-session": "ends the caller's own Scan several in the header's workspace: no id",
    "POST /api/dashboards": "adds a page to the header's workspace: no id",
    "PUT /api/dashboards/definition": (
        "a page's id names a page of the body's own ``read``, which the runner cannot "
        "build per probe; test_dashboard_all_pages compares B's page id, as a page and "
        "in ``delete``, with a never-existing one"
    ),
    "PUT /api/classes/builtin/{block}": (
        "a field's id is nested in the class's fields, a name the runner does not read; "
        "test_builtin_fields compares another workspace's field id with a never-existing one"
    ),
    "POST /api/dashboards/import": "adds a page from a file: no id in the body",
    "POST /api/label-templates": "adds a label template to the header's workspace: no id",
    "POST /api/maintenance/rules": (
        "adds a rule to the header's workspace: its search names classes and fields by name, no id"
    ),
    "POST /api/dashboards/import-pages": (
        "imports a file by a plan of page indexes: a page's id in the file is not read, and "
        "replace finds its page by name among the member's own workspace's"
    ),
    **{
        f"POST /api/dashboard-{kind}/preview": (
            "renders the definition it is sent: a card's search names a list or class by "
            "its name, not its id"
        )
        for kind in ("cards", "charts", "groups")
    },
}


async def _send(client: ProbeClient, method: str, path: str, body: Any = None, **query: str) -> Any:
    response = await client(ProbeRequest(method, path, tuple(query.items()), body))
    assert response.status < 300, (method, path, response.status, response.text)
    return json.loads(response.text) if response.text else None


async def _member(database, label: str) -> tuple[ProbeClient, str]:
    async with database.session_factory() as db:
        invite = await admins_invite(db)
    registered = await _send(
        _client({}),
        "POST",
        "/api/auth/register",
        {"username": f"{label}-{uuid4().hex[:8]}", "password": PASSWORD, "invite_code": invite},
    )
    token = registered["access_token"]
    return _client({"authorization": f"Bearer {token}"}), token


async def _reserved(database, client: ProbeClient, list_id: str) -> str:
    """A visitor's reservation on the static list's first Thing, as its link
    makes one; the id the list's members remove it by."""

    await _send(client, "PATCH", f"/api/lists/{list_id}", {"reservations": "shown"})
    async with database.session_factory() as db:
        item = (
            await db.execute(sa.select(ListItem).where(ListItem.list_id == UUID(list_id)).limit(1))
        ).scalar_one()
        reservation = ListReservation(
            workspace_id=item.workspace_id, list_item_id=item.id, holder_hash=uuid4().hex * 2
        )
        db.add(reservation)
        await db.commit()
        return str(reservation.id)


async def _seed(
    database, client: ProbeClient, token: str, label: str, files_on: str, asset_id: int
) -> dict[str, str]:
    """One workspace's Things, named after ``label``."""

    rack = await _send(
        client,
        "POST",
        "/api/classes",
        {
            "name": f"{label} rack class",
            "fields": [
                {"name": f"{label} label", "type": "text", "required": True},
                {"name": f"{label} bays", "type": "item", "min": 1},
            ],
        },
    )
    spare_class = await _send(client, "POST", "/api/classes", {"name": f"{label} spare class"})
    label_field, bays = (field["id"] for field in rack["fields"])
    shelf = await _send(
        client,
        "POST",
        "/api/things",
        {
            "name": f"{label} shelf",
            "tags": [f"{label}-tag"],
            "class_ids": [rack["id"]],
            "field_values": [{"field_id": label_field, "value": f"{label} value"}],
        },
    )
    lamp = await _send(
        client,
        "POST",
        "/api/things",
        {
            "name": f"{label} lamp",
            "parent_id": shelf["id"],
            "slot_field_id": bays,
            "notes": f"{label} notes",
            # Both workspaces buy on one site; each names its own shop.
            "vendor": f"{label} shop",
            "link": "https://shop.example.com/lamp",
            "class_ids": [rack["id"]],
            # A number only this workspace has.
            "asset_id": asset_id,
        },
    )
    await _send(client, "PATCH", f"/api/things/{lamp['id']}", {"status": "wanted"})
    spare = await _send(client, "POST", "/api/things", {"name": f"{label} spare"})
    # A value the lamp kept from a class taken off it: an archived value its
    # rack class's field of the same name takes back by hand.
    kept = await _send(
        client,
        "POST",
        "/api/classes",
        {
            "name": f"{label} kept class",
            "fields": [
                {"name": f"{label} label", "type": "text"},
                {"name": "Kept", "type": "text"},
            ],
        },
    )
    await _send(
        client,
        "PATCH",
        f"/api/things/{lamp['id']}",
        {
            "add_class_ids": [kept["id"]],
            "field_values": [
                {"field_id": item["id"], "value": f"{label} kept"} for item in kept["fields"]
            ],
        },
    )
    unkept = await _send(client, "DELETE", f"/api/things/{lamp['id']}/classes/{kept['id']}")
    archived = {item["field_name"]: item["id"] for item in unkept["archived_values"]}
    api_token = await _send(client, "POST", "/api/tokens", {"name": f"{label} token"})
    # The photo and the document hang from the lamp (B) or the shelf (A: A's
    # spare is deleted by the DELETE probe before the file DELETEs run).
    owner = {"lamp": lamp, "shelf": shelf}[files_on]["id"]
    status, photo = await upload(
        token, label, f"/api/things/{owner}/photos", image_bytes(), f"{label} photo.png"
    )
    assert status == 201, photo
    status, document = await upload(
        token, label, f"/api/things/{owner}/documents", PDF, f"{label} manual.pdf", kind="manual"
    )
    assert status == 201, document
    # A purchase with that document as its receipt: its id and its receipt's
    # are each workspace's own.
    bought = await _send(
        client,
        "POST",
        f"/api/things/{owner}/purchases",
        {
            "purchased_at": "2026-01-02",
            "vendor": f"{label} outlet",
            "total": "5.00",
            "currency": "EUR",
            "receipt_file_id": document["id"],
        },
    )
    service = await _send(
        client,
        "POST",
        f"/api/things/{owner}/maintenance",
        {
            "title": f"{label} service",
            "scheduled_on": datetime.now(UTC).date().isoformat(),
            "repeat": {"every": 1, "unit": "year"},
        },
    )
    history = await _send(client, "GET", f"/api/things/{lamp['id']}/events")
    # One import that ran (it stays listed), one uploaded and not started.
    status, finished = await upload_export(
        token, label, homebox_zip([entity(f"{label} imported")]), f"{label} first export.zip"
    )
    assert status == 201, finished
    await _send(client, "POST", f"/api/imports/{finished['id']}/start", {})
    assert await run_queued_import(database)
    status, export = await upload_export(
        token, label, homebox_zip([entity(f"{label} pending")]), f"{label} export.zip"
    )
    assert status == 201, export
    view = await _send(
        client,
        "POST",
        "/api/lists",
        {"name": f"{label} view", "q": f"{label}-query", "place_id": shelf["id"]},
    )
    picked = await _send(client, "POST", "/api/lists", {"kind": "static", "name": f"{label} picks"})
    await _send(
        client,
        "POST",
        f"/api/lists/{picked['id']}/items",
        {"thing_id": lamp["id"], "note": f"{label} note"},
    )
    home = (await _send(client, "GET", "/api/dashboards"))["dashboards"][0]
    card = await _send(
        client,
        "POST",
        f"/api/dashboards/{home['id']}/cards",
        {
            "kind": "query",
            "query": f'list:"{view["name"]}"',
            "aggregate": "count",
            "title": f"{label} card",
        },
    )
    template = await _send(client, "POST", "/api/label-templates", {"definition": _template(label)})
    rule = await _send(
        client, "POST", "/api/maintenance/rules", {"name": f"{label} rule", "q": "status:owned"}
    )
    # The shelf's tag, under a group tag (so the tag list shows both).
    (shelf_tag,) = await _send(client, "GET", "/api/things/tags")
    group_tag = await _send(client, "POST", "/api/things/tags", {"name": f"{label}-group"})
    await _send(
        client, "PATCH", f"/api/things/tags/{shelf_tag['id']}", {"parent_id": group_tag["id"]}
    )
    # A public link on the list, so its share routes answer the owner.
    await _send(client, "PUT", f"/api/lists/{view['id']}/share")
    me = await _send(client, "GET", "/api/auth/me")
    (workspace,) = (await _send(client, "GET", "/api/workspaces"))["workspaces"]
    invite = await _send(
        client,
        "POST",
        f"/api/workspaces/{workspace['id']}/invites",
        {"role": "viewer", "note": f"{label} invite"},
    )
    return {
        "workspace_id": workspace["id"],
        "user_id": me["id"],
        "invite_id": invite["id"],
        "thing_id": lamp["id"],
        "asset": lamp["asset_label"],
        "parent_id": shelf["id"],
        "spare_id": spare["id"],
        "token_id": api_token["id"],
        "photo_id": photo["id"],
        "document_id": document["id"],
        "purchase_id": bought["purchase"]["id"],
        "entry_id": service["id"],
        "series_id": service["series_id"],
        "event_id": history["items"][-1]["id"],
        # Restore takes one back (into the rack's field), Delete the other.
        "restorable_id": archived[f"{label} label"],
        "archived_id": archived["Kept"],
        "class_id": rack["id"],
        "spare_class_id": spare_class["id"],
        "item_field_id": bays,
        "text_field_id": label_field,
        "import_id": export["id"],
        "finished_import_id": finished["id"],
        "list_id": view["id"],
        "static_list_id": picked["id"],
        "card_id": card["id"],
        "dashboard_id": home["id"],
        "template_id": template["id"],
        "reservation_id": await _reserved(database, client, picked["id"]),
        "notification_id": await _notice(database, me["id"], workspace["id"], label),
        "tag_id": shelf_tag["id"],
        "group_tag_id": group_tag["id"],
        "rule_id": rule["id"],
    }


def _template(label: str) -> dict:
    """A label template's definition, named for its workspace."""

    return {
        "name": f"{label} template",
        "size": "12x40",
        "items": [{"qrcode": {"x": 0, "y": 0, "size": 12}}, {"text": "{name}", "x": 13, "y": 1}],
    }


async def _notice(database, user_id: str, workspace_id: str, label: str) -> str:
    """One unread notification of the account, as the maintenance job writes them."""

    async with database.session_factory() as db, db.begin():
        notice = Notification(
            user_id=UUID(user_id),
            workspace_id=UUID(workspace_id),
            event="maintenance.due",
            title=f"{label} notice",
            dedupe_key=f"probe:{label}",
        )
        db.add(notice)
        await db.flush()
        return str(notice.id)


def _route_ids(foreign: dict[str, str], own: dict[str, str]) -> dict[str, RouteIds]:
    """Where a name means another entity than in ``foreign_ids``: the Thing
    that carries the class, its text field, the class nothing carries."""

    def ids(**names: str) -> RouteIds:
        return RouteIds(
            foreign={name: foreign[key] for name, key in names.items()},
            own={name: own[key] for name, key in names.items()},
        )

    on_shelf = ids(thing_id="parent_id")
    # A tag's parent is a tag: the group tag, never a Thing.
    under_group = ids(parent_id="group_tag_id")
    return {
        "POST /api/things/tags": under_group,
        "PATCH /api/things/tags/{tag_id}": ids(tag_id="tag_id", parent_id="group_tag_id"),
        "POST /api/things": ids(field_id="text_field_id"),
        "PUT /api/things/{thing_id}/fields": ids(thing_id="parent_id", field_id="text_field_id"),
        # The edit form's Save: the classes the Thing keeps and their values.
        # Classes it keeps, one it gains, and one it does not carry to remove.
        "PATCH /api/things/{thing_id}": ids(
            thing_id="parent_id",
            field_id="text_field_id",
            add_class_id="class_id",
            remove_class_id="spare_class_id",
        ),
        "PUT /api/things/{thing_id}/slot": ids(thing_id="thing_id"),
        "GET /api/workspaces/holding/{kind}/{item_id}": ids(item_id="thing_id"),
        "DELETE /api/things/{thing_id}/events/{event_id}": ids(
            thing_id="thing_id", event_id="event_id"
        ),
        "DELETE /api/things/{thing_id}/classes/{class_id}": ids(thing_id="thing_id"),
        "POST /api/things/{thing_id}/archived-values/{archived_id}/restore": ids(
            thing_id="thing_id", archived_id="restorable_id"
        ),
        "DELETE /api/things/{thing_id}/archived-values/{archived_id}": ids(
            thing_id="thing_id", archived_id="archived_id"
        ),
        # The spare Thing is gone by then: the Thing DELETE probe deletes it.
        "DELETE /api/things/{thing_id}/builtin/{block}": ids(thing_id="thing_id"),
        "PUT /api/things/{thing_id}/slots/{field_id}": on_shelf,
        "DELETE /api/things/{thing_id}/slots/{field_id}": on_shelf,
        "GET /api/things/{thing_id}/slots/{field_id}/candidates": on_shelf,
        # A static list's Things: B's list with B's lamp in it, A's with A's.
        **{
            route: ids(list_id="static_list_id", thing_id="thing_id")
            for route in (
                "GET /api/lists/{list_id}/items",
                "POST /api/lists/{list_id}/items",
                "PATCH /api/lists/{list_id}/items/{thing_id}",
                "DELETE /api/lists/{list_id}/items/{thing_id}",
            )
        },
        "PUT /api/lists/{list_id}/order": ids(list_id="static_list_id", thing_id="thing_id"),
        # ``ids`` are the pages put in order, the Things exported.
        "PUT /api/dashboards/order": ids(ids="dashboard_id"),
        "POST /api/things:export": ids(ids="thing_id"),
        "POST /api/things.csv": ids(ids="thing_id"),
        # The page opened last, by its id.
        "PUT /api/dashboards/last": ids(id="dashboard_id"),
        "PUT /api/label-template-defaults": ids(template="template_id"),
        # An item field accepts Things of these classes; a text field follows a
        # field; the class extends another.
        "POST /api/classes": ids(
            accepts_class_id="class_id", field_id="text_field_id", parent_id="class_id"
        ),
        # A static list's reservations: B's list with B's visitor's, A's with A's.
        **{
            route: ids(list_id="static_list_id")
            for route in (
                "GET /api/lists/{list_id}/reservations",
                "DELETE /api/lists/{list_id}/reservations",
                "DELETE /api/lists/{list_id}/reservations/{reservation_id}",
            )
        },
        "PUT /api/classes/{class_id}": ids(
            class_id="spare_class_id",
            accepts_class_id="class_id",
            field_id="text_field_id",
            parent_id="class_id",
        ),
        "DELETE /api/classes/{class_id}": ids(class_id="spare_class_id"),
        # Starting A's pending import makes it run: the delete takes the one that ran.
        "DELETE /api/imports/{import_id}": ids(import_id="finished_import_id"),
        **{
            route: RouteIds(own={"thing_id": own["parent_id"]})
            for route in (
                "PUT /api/things/{thing_id}/photos/order",
                "POST /api/things/{thing_id}/photos/{photo_id}/cover",
                "DELETE /api/things/{thing_id}/photos/{photo_id}",
                "PATCH /api/things/{thing_id}/documents/{document_id}",
                "DELETE /api/things/{thing_id}/documents/{document_id}",
                "POST /api/things/{thing_id}/purchases",
                "PATCH /api/things/{thing_id}/purchases/{purchase_id}",
                "DELETE /api/things/{thing_id}/purchases/{purchase_id}",
                "PATCH /api/things/{thing_id}/maintenance/{entry_id}",
                "DELETE /api/things/{thing_id}/maintenance/{entry_id}",
                "POST /api/things/{thing_id}/maintenance/{entry_id}/done",
                "POST /api/things/{thing_id}/maintenance/{entry_id}/skip",
                "PATCH /api/things/{thing_id}/maintenance-series/{series_id}",
                "DELETE /api/things/{thing_id}/maintenance-series/{series_id}",
            )
        },
    }


def _class_body(name: str, ids: dict[str, str]) -> dict:
    return {
        "name": name,
        "parent_id": ids["parent_id"],
        "fields": [
            {"name": "Bay", "type": "item", "accepts_class_ids": [ids["accepts_class_id"]]},
            # Following another workspace's field. Values are copied only from a
            # field of the class itself (test_field_defaults_follow: another
            # workspace's is no such field).
            {"name": "Copy", "type": "text", "follows": {"field_id": ids["field_id"]}},
        ],
    }


@pytest.mark.asyncio
async def test_no_route_lets_one_workspace_reach_anothers_things() -> None:
    from inator_backend_kit.search import search_budget_seconds

    from app.main import app
    from app.transport.dependencies import get_db
    from app.transport.http.exports import csv_export_rate_limit

    async with fresh_database() as database:

        async def _db():
            async with database.session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = _db
        # The probe asks for a CSV more often than one client may in a minute
        # (6), each time as the same client; test_csv_export covers the limit.
        app.dependency_overrides[csv_export_rate_limit] = lambda: None
        # A slow runner past the search's two seconds would leave groups out of
        # one answer and not the other: no leak, but it would read as one.
        app.dependency_overrides[search_budget_seconds] = lambda: float("inf")
        try:
            client_a, token_a = await _member(database, "alice")
            client_b, token_b = await _member(database, "bob")
            foreign = await _seed(database, client_b, token_b, "bob", files_on="lamp", asset_id=900)
            own = await _seed(database, client_a, token_a, "alice", files_on="shelf", asset_id=901)
            # The fresh rows below give A more workspaces: A names its own, as the app's client does.
            client_a = _client(
                {"authorization": f"Bearer {token_a}", "x-workspace-id": own["workspace_id"]}
            )

            # A layout names every card its dashboard has: A's control sends A's
            # cards as they are just before it (B's is refused by its path first).
            layout_now: list[dict[str, Any]] = []
            # A class save carries the updated_at its editor read: A's spare
            # class's, read again right before A's own save.
            spare = await _send(client_a, "GET", f"/api/classes/{own['spare_class_id']}")
            class_read_at = [spare["updated_at"]]
            # The shared pages in their order, read right before A's own reorder.
            order_now: list[str] = []

            async def fresh_own_ids(route: str) -> dict[str, str]:
                # A list's Things change under each control: a fresh static list
                # of A's holding a fresh Thing (empty for the one that puts one in).
                if route.startswith(
                    (
                        "POST /api/lists/{list_id}/items",
                        "PATCH /api/lists/{list_id}/items",
                        "DELETE /api/lists/{list_id}/items",
                        "PUT /api/lists/{list_id}/order",
                    )
                ):
                    fresh = await _send(
                        client_a,
                        "POST",
                        "/api/lists",
                        {"kind": "static", "name": f"probe list {uuid4().hex[:6]}"},
                    )
                    thing = await _send(client_a, "POST", "/api/things", {"name": "probe pick"})
                    if not route.startswith("POST"):
                        await _send(
                            client_a,
                            "POST",
                            f"/api/lists/{fresh['id']}/items",
                            {"thing_id": thing["id"]},
                        )
                    return {"list_id": fresh["id"], "thing_id": thing["id"]}
                # Remove takes a Thing out of A's Scan several: a fresh one A put in.
                if route == "DELETE /api/scan-session/items/{thing_id}":
                    thing = await _send(client_a, "POST", "/api/things", {"name": "probe scan"})
                    await _send(
                        client_a, "POST", "/api/scan-session/items", {"thing_id": thing["id"]}
                    )
                    return {"thing_id": thing["id"]}
                # Removing reservations takes them away: a fresh list of A's with one.
                if route.startswith("DELETE /api/lists/{list_id}/reservations"):
                    fresh = await _send(
                        client_a,
                        "POST",
                        "/api/lists",
                        {"kind": "static", "name": f"probe reserved {uuid4().hex[:6]}"},
                    )
                    thing = await _send(client_a, "POST", "/api/things", {"name": "probe gift"})
                    await _send(
                        client_a,
                        "POST",
                        f"/api/lists/{fresh['id']}/items",
                        {"thing_id": thing["id"]},
                    )
                    reservation = await _reserved(database, client_a, fresh["id"])
                    return {"list_id": fresh["id"], "reservation_id": reservation}
                # A list's link changes under each control: a fresh shared list of A's.
                if "/api/lists/{list_id}/share" in route:
                    fresh = await _send(
                        client_a, "POST", "/api/lists", {"name": f"probe share {uuid4().hex[:6]}"}
                    )
                    await _send(client_a, "PUT", f"/api/lists/{fresh['id']}/share")
                    return {"list_id": fresh["id"]}
                # Closing or stopping a series takes its open entry away: a
                # fresh repeating one of A's.
                if route in (
                    "POST /api/things/{thing_id}/maintenance/{entry_id}/done",
                    "POST /api/things/{thing_id}/maintenance/{entry_id}/skip",
                    "DELETE /api/things/{thing_id}/maintenance-series/{series_id}",
                ):
                    entry = await _send(
                        client_a,
                        "POST",
                        f"/api/things/{own['parent_id']}/maintenance",
                        {"title": "probe repeat", "repeat": {"every": 1, "unit": "week"}},
                    )
                    return {"entry_id": entry["id"], "series_id": entry["series_id"]}
                # The two controls that take what they name away get rows of
                # their own: a shared workspace of A's, one with a member to remove.
                # Removing a card takes it away: a fresh one of A's.
                if route == "DELETE /api/dashboard-cards/{card_id}":
                    card = await _send(
                        client_a,
                        "POST",
                        f"/api/dashboards/{own['dashboard_id']}/cards",
                        {"kind": "query", "query": "", "aggregate": "count"},
                    )
                    return {"card_id": card["id"]}
                # Deleting a dashboard takes it away (and A keeps its last shared one),
                # saving a definition replaces its cards: a fresh one.
                if route in (
                    "DELETE /api/dashboards/{dashboard_id}",
                    "PUT /api/dashboards/{dashboard_id}/definition",
                ):
                    page = await _send(
                        client_a, "POST", "/api/dashboards", {"name": "probe", "scope": "shared"}
                    )
                    return {"dashboard_id": page["id"]}
                # A group's content is saved on a group: A's Counts.
                if route == "PUT /api/dashboard-cards/{card_id}/group":
                    board = own["dashboard_id"]
                    cards = await _send(client_a, "GET", f"/api/dashboards/{board}/cards")
                    (group, *_rest) = [one for one in cards["cards"] if one["kind"] == "group"]
                    return {"card_id": group["id"]}
                # A chart's content is saved on a chart: a fresh one of A's.
                if route == "PUT /api/dashboard-cards/{card_id}/chart":
                    chart = await _send(
                        client_a, "POST", f"/api/dashboards/{own['dashboard_id']}/charts", {}
                    )
                    return {"card_id": chart["id"]}
                # Deleting a maintenance rule takes it away: a fresh one of A's.
                if route == "DELETE /api/maintenance/rules/{rule_id}":
                    fresh = await _send(
                        client_a,
                        "POST",
                        "/api/maintenance/rules",
                        {"name": "probe rule", "q": "status:owned"},
                    )
                    return {"rule_id": fresh["id"]}
                # Deleting a label template takes it away: a fresh one of A's.
                if route == "DELETE /api/label-templates/{template_id}":
                    fresh = await _send(
                        client_a,
                        "POST",
                        "/api/label-templates",
                        {"definition": _template(f"probe {uuid4().hex[:6]}")},
                    )
                    return {"template_id": fresh["id"]}
                if route == "DELETE /api/workspaces/{workspace_id}":
                    doomed = await _send(
                        client_a, "POST", "/api/workspaces", {"name": "probe doomed"}
                    )
                    return {"workspace_id": doomed["id"]}
                if route == "DELETE /api/workspaces/{workspace_id}/members/{user_id}":
                    shared = await _send(
                        client_a, "POST", "/api/workspaces", {"name": "probe shared"}
                    )
                    invite = await _send(
                        client_a, "POST", f"/api/workspaces/{shared['id']}/invites", {}
                    )
                    carol, _token = await _member(database, f"carol-{uuid4().hex[:6]}")
                    await _send(carol, "POST", f"/api/workspace-invites/{invite['code']}/accept")
                    carol_id = (await _send(carol, "GET", "/api/auth/me"))["id"]
                    return {"workspace_id": shared["id"], "user_id": carol_id}
                # An order names every shared page there is now: A's, read again.
                if route == "PUT /api/dashboards/order":
                    listed = await _send(client_a, "GET", "/api/dashboards")
                    order_now[:] = [
                        page["id"] for page in listed["dashboards"] if page["scope"] == "shared"
                    ]
                if route == "PUT /api/classes/{class_id}":
                    spare = await _send(client_a, "GET", f"/api/classes/{own['spare_class_id']}")
                    class_read_at[:] = [spare["updated_at"]]
                if route == "PUT /api/dashboards/{dashboard_id}/layout":
                    board = own["dashboard_id"]
                    cards = await _send(client_a, "GET", f"/api/dashboards/{board}/cards")
                    layout_now[:] = [
                        {key: card[key] for key in ("key", "column", "span", "hidden")}
                        for card in cards["cards"]
                    ]
                return {}

            report = await run_cross_workspace_probes(
                app.openapi(),
                fresh_own_ids=fresh_own_ids,
                client_a=client_a,
                client_b=client_b,
                foreign_ids={
                    "thing_id": foreign["thing_id"],
                    "asset": foreign["asset"],
                    "parent_id": foreign["parent_id"],
                    "within": foreign["parent_id"],
                    "token_id": foreign["token_id"],
                    "class_id": foreign["class_id"],
                    "field_id": foreign["item_field_id"],
                    "slot_field_id": foreign["item_field_id"],
                    "photo_id": foreign["photo_id"],
                    "document_id": foreign["document_id"],
                    "purchase_id": foreign["purchase_id"],
                    "receipt_file_id": foreign["document_id"],
                    "entry_id": foreign["entry_id"],
                    "series_id": foreign["series_id"],
                    "import_id": foreign["import_id"],
                    "destination_id": foreign["parent_id"],
                    "workspace_id": foreign["workspace_id"],
                    "user_id": foreign["user_id"],
                    "invite_id": foreign["invite_id"],
                    "list_id": foreign["list_id"],
                    "place_id": foreign["parent_id"],
                    "card_id": foreign["card_id"],
                    "dashboard_id": foreign["dashboard_id"],
                    "template_id": foreign["template_id"],
                    "reservation_id": foreign["reservation_id"],
                    "notification_id": foreign["notification_id"],
                    "tag_id": foreign["tag_id"],
                    "rule_id": foreign["rule_id"],
                },
                own_ids={
                    "thing_id": own["spare_id"],
                    "asset": own["asset"],
                    "parent_id": own["parent_id"],
                    "within": own["parent_id"],
                    "token_id": own["token_id"],
                    "class_id": own["class_id"],
                    "field_id": own["item_field_id"],
                    "slot_field_id": own["item_field_id"],
                    "photo_id": own["photo_id"],
                    "document_id": own["document_id"],
                    "purchase_id": own["purchase_id"],
                    "receipt_file_id": own["document_id"],
                    "entry_id": own["entry_id"],
                    "series_id": own["series_id"],
                    "import_id": own["import_id"],
                    "destination_id": own["parent_id"],
                    "workspace_id": own["workspace_id"],
                    "user_id": own["user_id"],
                    "invite_id": own["invite_id"],
                    "list_id": own["list_id"],
                    "place_id": own["parent_id"],
                    "card_id": own["card_id"],
                    "dashboard_id": own["dashboard_id"],
                    "template_id": own["template_id"],
                    "reservation_id": own["reservation_id"],
                    "notification_id": own["notification_id"],
                    "tag_id": own["tag_id"],
                    "rule_id": own["rule_id"],
                },
                route_ids=_route_ids(foreign, own),
                # An asset id is a number, not a uuid: one neither workspace has.
                # A static list's order names exactly its Things: any other, B's or
                # none, is a 409, as is a page order that is not the pages there are.
                refusal_statuses={400, 403, 404, 409, 422},
                absent_id=lambda name: "000-777" if name == "asset" else str(uuid4()),
                shared_values={
                    "asset_id": "body field: a number, not a workspace id",
                    # A built-in class: the same two in every workspace.
                    "block": "purchase",
                    # Which of my workspaces has it: asked of B's Thing.
                    "kind": "thing",
                    # A site both workspaces' lamps were bought on.
                    "domain": "example.com",
                    # Blank labels' free codes: numbers, the same in every workspace.
                    "start": "1",
                    "count": "3",
                    # The global search's text: B's own markers all hold it, so a
                    # provider without its workspace filter answers with them.
                    "q": "bob",
                },
                foreign_markers=[
                    "bob shelf",
                    "bob lamp",
                    "bob shop",
                    "bob notes",
                    "bob-tag",
                    "bob token",
                    "bob rack class",
                    "bob bays",
                    "bob photo",
                    "bob manual",
                    "bob outlet",
                    "bob service",
                    "bob export",
                    "bob invite",
                    "bob view",
                    "bob-query",
                    "bob card",
                    "bob template",
                    "bob notice",
                ],
                excluded={
                    **NO_ID_ROUTES,
                    **SSO_ROUTES,
                    **AVATAR_ROUTES,
                    **WORKSPACE_AVATAR_ROUTES,
                    **PUSH_DEVICE_ROUTES,
                    **BROWSER_SESSION_ROUTES,
                    **{
                        route: (
                            "an invite code is the capability to join its workspace, by "
                            "design; test_workspaces_api covers used, revoked and expired codes"
                        )
                        for route in (
                            "GET /api/workspace-invites/{code}",
                            "POST /api/workspace-invites/{code}/accept",
                        )
                    },
                    **{
                        route: (
                            "a public link's token is the capability to read its list, by "
                            "design, with no workspace or account; test_list_shares_api covers "
                            "replaced and turned-off links and photos outside the list, "
                            "test_list_reservations_api refs of another link and keys"
                        )
                        for route in PUBLIC_LIST_ROUTES
                    },
                    **{
                        route: (
                            "invite codes are installation-wide and admin-only, not workspace rows"
                        )
                        for route in (
                            "DELETE /api/invites/{code}",
                            "DELETE /api/invites/by-id/{invite_id}",
                        )
                    },
                    **{
                        route: (
                            "accounts are installation-wide and the routes admin-only (403 "
                            "admin_required to anyone else), not workspace rows; "
                            "test_admin_api covers who may call them"
                        )
                        for route in ADMIN_USER_ROUTES
                    },
                    **{
                        route: (
                            "answers 200 with a result per Thing named, B's as a never-existing "
                            "one (thing.not_found), so no refusal status for the probe to read; "
                            "test_bulk_api compares B's ids, parent and list with absent ones"
                        )
                        for route in (
                            "POST /api/things:bulk",
                            "POST /api/lists/{list_id}/items:bulk",
                        )
                    },
                    "POST /api/scan-session/items:remove": (
                        "answers 200 with the caller's own selection, B's ids taking out nothing "
                        "as never-existing ones do, so no refusal status for the probe to read; "
                        "test_scan_session removes B's Thing from A's and B keeps it"
                    ),
                    "POST /api/things:inside": (
                        "answers 200 with a count, B's ids holding nothing as never-existing "
                        "ones do, so no refusal status for the probe to read; "
                        "test_status_inside counts B's box from another workspace"
                    ),
                    "POST /api/things:bulk-search": (
                        "B's place in the search finds nothing (409 with count 0), B's parent "
                        "and class are absent ones (404), B's ids left out change nothing: "
                        "test_bulk_search_api compares them with absent ones"
                    ),
                    "POST /api/things:bulk-edit": (
                        "names Things in a list (ids) or by search: B's ids answer 404 "
                        "thing.not_found and change nothing, B's place in the search finds "
                        "nothing; test_bulk_edit_api names B's Thing beside A's"
                    ),
                    "POST /api/things:bulk-edit/{edit_id}/undo": (
                        "an edit id exists only once an edit is applied; B's answers 404 "
                        "thing.bulk_edit_not_found and puts nothing back: test_bulk_edit_api "
                        "undoes A's edit as B"
                    ),
                    "GET /api/things/children": (
                        "answers 200 with a page per parent named, B's holding nothing as a "
                        "never-existing one does, as GET /api/things?parent_id does; asserted "
                        "below with the optional filters, and test_thing_children_api compares"
                    ),
                    "GET /api/things/{thing_id}/export": (
                        "a compressed ZIP, new on every answer (its export id and time): no "
                        "marker shows in it; test_exports_api reads one and asserts the 404"
                    ),
                    "POST /api/things/asset-ids/blanks-printed": (
                        "takes no id, only a number (the highest code printed on a blank "
                        "label) for the caller's own workspace; test_asset_ids asserts another "
                        "workspace's Add blank code is unchanged and a viewer is refused"
                    ),
                    "GET /api/export": (
                        "the caller's own workspace as a compressed ZIP, new on every answer "
                        "(its export id and time), so B's two answers always differ; it takes "
                        "no id and test_exports_api asserts each workspace exports only its own"
                    ),
                    **{
                        f"POST /api/things/{{thing_id}}/{kind}": (
                            "multipart upload the JSON probe client cannot send; "
                            "test_files_api covers B's thing_id"
                        )
                        for kind in ("photos", "documents")
                    },
                    "POST /api/imports/homebox": (
                        "raw ZIP upload the JSON probe client cannot send; it takes no id "
                        "and test_imports_api covers where an import lands"
                    ),
                    "POST /api/imports/thinginator": (
                        "raw ZIP upload the JSON probe client cannot send; it takes no id "
                        "and test_own_import_api covers where an import lands"
                    ),
                },
                bodies={
                    "POST /api/things/tags": lambda ids: {
                        "name": "probe tag",
                        "parent_id": ids["parent_id"],
                    },
                    "PATCH /api/things/tags/{tag_id}": lambda ids: {"parent_id": ids["parent_id"]},
                    "PATCH /api/workspaces/{workspace_id}": {"name": "probe workspace"},
                    "PUT /api/workspaces/{workspace_id}/default-search": {
                        "default_search": "status:any"
                    },
                    "PUT /api/workspaces/{workspace_id}/default-classes": lambda ids: {
                        "class_ids": [ids["class_id"]]
                    },
                    "DELETE /api/workspaces/{workspace_id}": {"confirm_name": "probe doomed"},
                    "PATCH /api/workspaces/{workspace_id}/members/{user_id}": {"role": "owner"},
                    "POST /api/workspaces/{workspace_id}/invites": {"role": "viewer"},
                    "POST /api/things": lambda ids: {
                        "name": "probe thing",
                        "parent_id": ids["parent_id"],
                        "slot_field_id": ids["slot_field_id"],
                        "class_ids": [ids["class_id"]],
                        "field_values": [{"field_id": ids["field_id"], "value": "probe"}],
                    },
                    "PATCH /api/things/{thing_id}": lambda ids: {
                        "notes": "probe",
                        "remove_class_ids": [ids["remove_class_id"]],
                        "add_class_ids": [ids["add_class_id"]],
                        "field_values": [{"field_id": ids["field_id"], "value": "probe"}],
                    },
                    "POST /api/things/{thing_id}/move": lambda ids: {
                        "parent_id": ids["parent_id"],
                        "slot_field_id": ids["slot_field_id"],
                    },
                    "POST /api/things/{thing_id}/classes": lambda ids: {
                        "class_id": ids["class_id"]
                    },
                    "PUT /api/things/{thing_id}/fields": lambda ids: {
                        "values": [{"field_id": ids["field_id"], "value": "probe"}]
                    },
                    # A receipt is one of this Thing's documents: B's one is refused.
                    "POST /api/things/{thing_id}/purchases": lambda ids: {
                        "vendor": "probe",
                        "receipt_file_id": ids["receipt_file_id"],
                    },
                    "PATCH /api/things/{thing_id}/purchases/{purchase_id}": lambda ids: {
                        "receipt_file_id": ids["receipt_file_id"]
                    },
                    "POST /api/things/{thing_id}/maintenance": lambda ids: {"title": "probe"},
                    "PATCH /api/things/{thing_id}/maintenance/{entry_id}": lambda ids: {
                        "title": "probe"
                    },
                    "POST /api/things/{thing_id}/maintenance/{entry_id}/done": {
                        "done_on": "2026-01-01"
                    },
                    "POST /api/things/{thing_id}/maintenance/{entry_id}/skip": {"on": "2026-01-01"},
                    "PATCH /api/things/{thing_id}/maintenance-series/{series_id}": {"every": 2},
                    "PUT /api/things/{thing_id}/slot": lambda ids: {
                        "slot_field_id": ids["slot_field_id"]
                    },
                    "PUT /api/things/{thing_id}/slots/{field_id}": {"min": 1, "max": 4},
                    "POST /api/classes": lambda ids: _class_body("probe new class", ids),
                    "PUT /api/classes/{class_id}": lambda ids: {
                        **_class_body("probe edited", ids),
                        "updated_at": class_read_at[0],
                    },
                    "PUT /api/things/{thing_id}/photos/order": lambda ids: {
                        "photo_ids": [ids["photo_id"]]
                    },
                    "PATCH /api/things/{thing_id}/documents/{document_id}": {"kind": "receipt"},
                    "POST /api/lists": lambda ids: {
                        "name": "probe view",
                        "place_id": ids["place_id"],
                    },
                    "PATCH /api/maintenance/rules/{rule_id}": {"name": "probe rule"},
                    "PUT /api/maintenance/rules/{rule_id}/things/{thing_id}": {"ignored": True},
                    "PATCH /api/lists/{list_id}": lambda ids: {
                        "name": "probe renamed view",
                        "place_id": ids["place_id"],
                    },
                    "POST /api/lists/{list_id}/items": lambda ids: {"thing_id": ids["thing_id"]},
                    "POST /api/scan-session/items": lambda ids: {"thing_id": ids["thing_id"]},
                    "PATCH /api/lists/{list_id}/items/{thing_id}": {"note": "probe note"},
                    "PUT /api/lists/{list_id}/order": lambda ids: {"thing_ids": [ids["thing_id"]]},
                    # B's page first, then A's others: A's control is A's order as it is.
                    "PUT /api/dashboards/order": lambda ids: {
                        "ids": [ids["ids"], *(one for one in order_now if one != ids["ids"])]
                    },
                    "POST /api/things:export": lambda ids: {"ids": [ids["ids"]]},
                    "POST /api/things.csv": lambda ids: {"ids": [ids["ids"]]},
                    "PUT /api/dashboards/last": lambda ids: {"id": ids["id"]},
                    "PUT /api/label-templates/{template_id}": {"definition": _template("probe")},
                    "PUT /api/label-template-defaults": lambda ids: {
                        "size": "12x40",
                        "template": ids["template"],
                    },
                    # A card's search names a list by its name, not its id: no id in the body.
                    "POST /api/dashboards/{dashboard_id}/cards": {
                        "kind": "query",
                        "query": "",
                        "aggregate": "count",
                    },
                    "POST /api/dashboards/{dashboard_id}/groups": {
                        "tiles": [{"label": "probe tile"}]
                    },
                    "PUT /api/dashboard-cards/{card_id}/group": {
                        "tiles": [{"label": "probe tile"}]
                    },
                    "POST /api/dashboards/{dashboard_id}/charts": {"title": "probe chart"},
                    "PATCH /api/dashboards/{dashboard_id}": {"name": "probe page"},
                    # A definition names nothing by id; what was read is the fresh page as made.
                    "PUT /api/dashboards/{dashboard_id}/definition": {
                        "read_digest": definition_digest(
                            DashboardDefinition(name="probe", cards=[])
                        ),
                        "definition": {"name": "probe page", "cards": []},
                    },
                    "PUT /api/dashboard-cards/{card_id}/chart": {"title": "probe chart"},
                    "PATCH /api/dashboard-cards/{card_id}": {"title": "probe card"},
                    "POST /api/dashboard-cards/{card_id}/duplicate": lambda ids: {
                        "dashboard_id": ids["dashboard_id"]
                    },
                    "PUT /api/dashboards/{dashboard_id}/layout": lambda ids: {"cards": layout_now},
                    "POST /api/imports/{import_id}/start": lambda ids: {
                        "conflict_policy": "skip",
                        "destination_id": ids["destination_id"],
                    },
                },
            )
            report.assert_clean()
            assert set(report.excluded) == {
                "POST /api/things/asset-ids/blanks-printed",
                "GET /api/workspace-invites/{code}",
                "POST /api/workspace-invites/{code}/accept",
                "GET /api/things/{thing_id}/export",
                "GET /api/export",
                "DELETE /api/invites/{code}",
                "DELETE /api/invites/by-id/{invite_id}",
                *ADMIN_USER_ROUTES,
                *PUBLIC_LIST_ROUTES,
                "POST /api/things/{thing_id}/photos",
                "POST /api/things/{thing_id}/documents",
                "POST /api/imports/homebox",
                "POST /api/imports/thinginator",
                "POST /api/things:bulk",
                "POST /api/lists/{list_id}/items:bulk",
                "POST /api/things:inside",
                "POST /api/scan-session/items:remove",
                "POST /api/things:bulk-search",
                "POST /api/things:bulk-edit",
                "POST /api/things:bulk-edit/{edit_id}/undo",
                "GET /api/things/children",
                *NO_ID_ROUTES,
                *SSO_ROUTES,
                *AVATAR_ROUTES,
                *WORKSPACE_AVATAR_ROUTES,
                *PUSH_DEVICE_ROUTES,
                *BROWSER_SESSION_ROUTES,
            }
            # The runner proves something only if it reached the routes.
            assert len(report.probed) >= 18, report.probed

            # The optional filters name a Thing too: B's answers like none.
            for name in ("parent_id", "within"):
                listed = await _send(client_a, "GET", "/api/things", **{name: foreign["parent_id"]})
                assert listed["items"] == [] and listed["total"] == 0
            children = await _send(
                client_a, "GET", "/api/things/children", parent_id=foreign["parent_id"]
            )
            assert [(page["items"], page["total"]) for page in children["parents"]] == [([], 0)]
            assert "bob" not in json.dumps(children)
            # The id-free summaries carry only A's own rows.
            for path in (
                "/api/things/tags",
                "/api/places",
                "/api/places/tree",
                "/api/dashboard",
                "/api/classes",
            ):
                text = json.dumps(await _send(client_a, "GET", path))
                assert "alice" in text, path
                assert "bob" not in text and foreign["parent_id"] not in text, path
            # A's own views were renamed and deleted by the probes; B's never show.
            views = json.dumps(await _send(client_a, "GET", "/api/lists"))
            assert "probe view" in views
            assert "bob" not in views and foreign["list_id"] not in views
            assert foreign["parent_id"] not in views
            bob_lists = (await _send(client_b, "GET", "/api/lists"))["items"]
            bob_view = next(one for one in bob_lists if one["id"] == foreign["list_id"])
            assert bob_view["name"] == "bob view" and bob_view["q"] == "bob-query"
            # B's static list still holds B's lamp, with B's note, and nothing of A's.
            (bob_pick,) = (
                await _send(client_b, "GET", f"/api/lists/{foreign['static_list_id']}/items")
            )["items"]
            assert bob_pick["thing"]["id"] == foreign["thing_id"]
            assert bob_pick["note"] == "bob note"
            # B's Things are all still where B put them.
            bob_lamp = await _send(client_b, "GET", f"/api/things/{foreign['thing_id']}")
            assert bob_lamp["parent_id"] == foreign["parent_id"]
            assert bob_lamp["notes"] == "bob notes"
            assert bob_lamp["slot"]["field_id"] == foreign["item_field_id"]
            bob_shelf = await _send(client_b, "GET", f"/api/things/{foreign['parent_id']}")
            (bob_class,) = bob_shelf["applied_classes"]
            assert bob_class["fields"][0]["value"] == "bob value"
            assert bob_class["fields"][1]["slot"]["max"] is None
        finally:
            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(csv_export_rate_limit, None)
            app.dependency_overrides.pop(search_budget_seconds, None)


async def _bare_workspace(db, label: str) -> Workspace:
    user = User(id=uuid7(), username=f"{label}-{uuid7()}", password_hash="not-used")
    workspace = Workspace(
        id=uuid7(), name=f"{label} home", kind="personal", personal_owner_user_id=user.id
    )
    db.add_all([user, workspace])
    await db.flush()
    db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await db.flush()
    return workspace


@pytest.mark.asyncio
async def test_a_thing_cannot_hang_from_another_workspaces_thing() -> None:
    # The composite tenant key (parent_id, workspace_id) is the database's own
    # isolation: it holds even where the application forgets to check. Plain
    # SQL, so no application or ORM guard stands in front of the key.
    async with fresh_database() as database, database.session_factory() as db:
        home_a = await _bare_workspace(db, "alice")
        home_b = await _bare_workspace(db, "bob")
        shelf_a = uuid7()
        connection = await db.connection()
        await connection.execute(
            sa.insert(Thing.__table__).values(
                id=shelf_a, workspace_id=home_a.id, name="A shelf", name_key="a shelf"
            )
        )
        with pytest.raises(sa.exc.IntegrityError):
            await connection.execute(
                sa.insert(Thing.__table__).values(
                    id=uuid7(),
                    workspace_id=home_b.id,
                    parent_id=shelf_a,
                    name="B lamp",
                    name_key="b lamp",
                )
            )
