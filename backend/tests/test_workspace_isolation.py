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
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
import sqlalchemy as sa
from inator_backend_kit import uuid7
from inator_backend_kit.workspace_testing import (
    ProbeClient,
    ProbeRequest,
    asgi_probe_client,
    find_unscoped_workspace_tables,
    run_cross_workspace_probes,
)

from db.base import Base
from db.models import InviteCode, Thing, User, Workspace, WorkspaceMembership
from tests.databases import fresh_database

# Tables with a workspace column that the kit's auth layer scopes itself.
GLOBAL_TABLES = {
    "workspace_memberships": "kit auth: who belongs to a workspace, read before any scope",
    "api_tokens": "kit auth: a token names the workspace it was minted for",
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


async def _send(client: ProbeClient, method: str, path: str, body: Any = None, **query: str) -> Any:
    response = await client(ProbeRequest(method, path, tuple(query.items()), body))
    assert response.status < 300, (method, path, response.status, response.text)
    return json.loads(response.text) if response.text else None


async def _member(database, label: str) -> ProbeClient:
    invite = f"invite-{uuid4().hex}"
    async with database.session_factory() as db:
        db.add(InviteCode(code=invite))
        await db.commit()
    registered = await _send(
        _client({}),
        "POST",
        "/api/auth/register",
        {"username": f"{label}-{uuid4().hex[:8]}", "password": PASSWORD, "invite_code": invite},
    )
    return _client({"authorization": f"Bearer {registered['access_token']}"})


async def _seed(client: ProbeClient, label: str) -> dict[str, str]:
    """One workspace's Things, named after ``label``."""

    shelf = await _send(
        client,
        "POST",
        "/api/things",
        {"name": f"{label} shelf", "is_place": True, "tags": [f"{label}-tag"]},
    )
    lamp = await _send(
        client,
        "POST",
        "/api/things",
        {"name": f"{label} lamp", "parent_id": shelf["id"], "notes": f"{label} notes"},
    )
    await _send(client, "PATCH", f"/api/things/{lamp['id']}", {"status": "wanted"})
    spare = await _send(client, "POST", "/api/things", {"name": f"{label} spare"})
    token = await _send(
        client, "POST", "/api/tokens", {"name": f"{label} token", "currentPassword": PASSWORD}
    )
    return {
        "thing_id": lamp["id"],
        "parent_id": shelf["id"],
        "spare_id": spare["id"],
        "token_id": token["id"],
    }


@pytest.mark.asyncio
async def test_no_route_lets_one_workspace_reach_anothers_things() -> None:
    from app.main import app
    from app.transport.dependencies import get_db

    async with fresh_database() as database:

        async def _db():
            async with database.session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = _db
        try:
            client_a = await _member(database, "alice")
            client_b = await _member(database, "bob")
            foreign = await _seed(client_b, "bob")
            own = await _seed(client_a, "alice")

            report = await run_cross_workspace_probes(
                app.openapi(),
                client_a=client_a,
                client_b=client_b,
                foreign_ids={
                    "thing_id": foreign["thing_id"],
                    "parent_id": foreign["parent_id"],
                    "within": foreign["parent_id"],
                    "token_id": foreign["token_id"],
                },
                own_ids={
                    "thing_id": own["spare_id"],
                    "parent_id": own["parent_id"],
                    "within": own["parent_id"],
                    "token_id": own["token_id"],
                },
                foreign_markers=["bob shelf", "bob lamp", "bob notes", "bob-tag", "bob token"],
                excluded={
                    "DELETE /api/invites/{code}": (
                        "invite codes are installation-wide and admin-only, not workspace rows"
                    ),
                },
                bodies={
                    "POST /api/things": lambda ids: {
                        "name": "probe thing",
                        "parent_id": ids["parent_id"],
                    },
                    "PATCH /api/things/{thing_id}": {"notes": "probe"},
                    "POST /api/things/{thing_id}/move": lambda ids: {"parent_id": ids["parent_id"]},
                },
            )
            report.assert_clean()
            assert report.excluded == ("DELETE /api/invites/{code}",)
            # The runner proves something only if it reached the routes.
            assert len(report.probed) >= 8, report.probed

            # The optional filters name a Thing too: B's answers like none.
            for name in ("parent_id", "within"):
                listed = await _send(client_a, "GET", "/api/things", **{name: foreign["parent_id"]})
                assert listed["items"] == [] and listed["total"] == 0
            # The id-free summaries carry only A's own rows.
            for path in ("/api/things/tags", "/api/places", "/api/places/tree", "/api/dashboard"):
                text = json.dumps(await _send(client_a, "GET", path))
                assert "alice" in text, path
                assert "bob" not in text and foreign["parent_id"] not in text, path
            # B's Things are all still where B put them.
            bob_lamp = await _send(client_b, "GET", f"/api/things/{foreign['thing_id']}")
            assert bob_lamp["parent_id"] == foreign["parent_id"]
            assert bob_lamp["notes"] == "bob notes"
        finally:
            app.dependency_overrides.pop(get_db, None)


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
