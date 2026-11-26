"""All of a member's pages as JSON, in one file: what Export all pages writes
and Edit all pages shows (``export_pages``), Edit all pages' Save
(``save_pages``: every page's name, order and cards, new pages and deleted
ones, at once or not at all) and Import of such a file (``import_pages``:
each page as its plan says: a new page, the page of the same name made the
file's, or skipped). Each page is as a page's definition is
(``definitions``), with its scope and, in Edit all pages, its id.

Edit all pages holds the pages the member may change: an owner's or an
editor's are the shared ones and their own, a viewer's only their own. A
viewer's shared pages are not in it and Save leaves them as they are; a
shared page given by a viewer, or by its id, is a problem of that page.

A page without an id is the page of the same name and scope, case and the
spaces around it aside, when only one is (and no other page of the file is
it by its id): pasting an exported file over the pages it came from updates
them, rather than adding each anew and deleting the one that was.
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.dashboard import pages
from app.application.dashboard.cards import (
    WRITE_ROLES,
    card_rows,
    dashboards_out,
    lock_dashboards,
)
from app.application.dashboard.definitions import (
    Location,
    _card_rows,
    _definition,
    _problems,
    definition_digest,
)
from app.contracts.dashboard import (
    DashboardDefinition,
    DashboardsDefinition,
    DashboardsDefinitionSaveIn,
    DashboardsImportIn,
    DashboardsOut,
    DashboardsPageDefinition,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import Dashboard, DashboardCard, DashboardTile

SHARED_READ_ONLY = "Shared pages are read-only for viewers: leave this page out"
NOT_YOURS = "No page of yours has this id: leave the id out to add a new page"
SHARED_FOR_EDITORS = "Only owners and editors add shared pages"
STAYS_SHARED = "A shared page stays shared"
LAST_SHARED = "The workspace keeps one shared page"


def _key(scope: str, name: str) -> tuple[str, str]:
    """What pages are matched by: scope and name, case and the spaces
    around it aside (as the editor matches them)."""

    return scope, name.strip().lower()


def _by_name(
    named: list[tuple[str, str] | None], held: list[Dashboard], *, which: str
) -> tuple[dict[int, Dashboard], list[tuple[Location, str]]]:
    """The page of ``held`` each of ``named`` (a page's scope and name; None:
    not matched) is, where only one of ``held`` has its name and scope and
    no other of ``named`` has them too. Where more than one could be, a
    problem of that page's name, ``which`` saying how to tell them apart."""

    candidates: dict[tuple[str, str], list[Dashboard]] = {}
    for dashboard in held:
        scope = "shared" if dashboard.owner_id is None else "personal"
        candidates.setdefault(_key(scope, dashboard.name), []).append(dashboard)
    wanting: dict[tuple[str, str], list[int]] = {}
    for index, page in enumerate(named):
        if page is not None and _key(*page) in candidates:
            wanting.setdefault(_key(*page), []).append(index)
    matched: dict[int, Dashboard] = {}
    problems: list[tuple[Location, str]] = []
    for key, indexes in wanting.items():
        found = candidates[key]
        if len(found) == 1 and len(indexes) == 1:
            matched[indexes[0]] = found[0]
            continue
        for index in indexes:
            name = named[index][1]  # type: ignore[index]
            message = (
                f"{len(found)} pages are named “{name}”: {which}"
                if len(found) > 1
                else f"{len(indexes)} pages here are named “{name}”, as one page is: {which}"
            )
            problems.append((("definition", "pages", index, "name"), message))
    return matched, problems


async def _clear_cards(db: AsyncSession, dashboard_id: UUID) -> dict[str, UUID]:
    """Takes a page's cards away, for those that replace them; the list each
    of its searches was kept in, by the search, for theirs."""

    rows = await card_rows(db, dashboard_id)
    list_ids = {
        row.query: row.list_id
        for row in reversed(rows)
        if row.kind == "query" and row.query and row.list_id
    }
    held_cards = select(DashboardCard.id).where(DashboardCard.dashboard_id == dashboard_id)
    await db.execute(delete(DashboardTile).where(DashboardTile.card_id.in_(held_cards)))
    await db.execute(delete(DashboardCard).where(DashboardCard.dashboard_id == dashboard_id))
    return list_ids


async def _pages(
    db: AsyncSession, workspace: OperationContext, *, editable: bool
) -> list[Dashboard]:
    """The member's pages in the strip's order (the shared ones, then their
    own); ``editable``: only those they may change."""

    own = Dashboard.owner_id == workspace.actor_id
    shared = Dashboard.owner_id.is_(None)
    if editable and workspace.role not in WRITE_ROLES:
        seen = own
    else:
        seen = shared | own
    return list(
        (
            await db.execute(
                select(Dashboard)
                .where(Dashboard.workspace_id == workspace.workspace_id, seen)
                .order_by(Dashboard.owner_id.is_not(None), Dashboard.position, Dashboard.id)
            )
        )
        .scalars()
        .all()
    )


async def _as_definition(db: AsyncSession, held: list[Dashboard]) -> DashboardsDefinition:
    out: list[DashboardsPageDefinition] = []
    for dashboard in held:
        one = await _definition(db, dashboard, await card_rows(db, dashboard.id))
        out.append(
            DashboardsPageDefinition(
                id=dashboard.id,
                name=one.name,
                scope="shared" if dashboard.owner_id is None else "personal",
                cards=one.cards,
            )
        )
    return DashboardsDefinition(pages=out)


def _one(page: DashboardsPageDefinition) -> DashboardDefinition:
    """The page as a page's own definition (its cards already hold)."""

    return DashboardDefinition.model_construct(name=page.name, cards=page.cards)


async def export_pages(
    workspace: OperationContext, db: AsyncSession, *, editable: bool = False
) -> DashboardsDefinition:
    """Every page the member sees (Export), or only those they may change
    (``editable``: Edit all pages)."""

    return await _as_definition(db, await _pages(db, workspace, editable=editable))


async def _card_problems(
    db: AsyncSession,
    workspace_id: UUID,
    definition: DashboardsDefinition,
    kept: dict[UUID, list] | None = None,
) -> list[tuple[Location, str]]:
    """What does not hold in the pages' cards. ``kept``: the cards of the
    pages as they are, by id; a page of the file whose cards are those is
    left as it is (``save_pages``), so a card of it that stopped reading
    since (a list deleted) shows its error there and blocks no other page."""

    found: list[tuple[Location, str]] = []
    for index, page in enumerate(definition.pages):
        if (
            kept is not None
            and page.id in kept
            and page.model_dump(mode="json")["cards"] == kept[page.id]
        ):
            continue
        for where, message in await _problems(db, workspace_id, _one(page)):
            found.append((("definition", "pages", index, *where), message))
    return found


def _counted(scopes: list[str]) -> list[tuple[Location, str]]:
    """Too many pages of a scope, where the file says so."""

    found: list[tuple[Location, str]] = []
    for scope, label in (("shared", "shared pages"), ("personal", "pages of your own")):
        if scopes.count(scope) > pages.MAX_DASHBOARDS:
            found.append((("definition", "pages"), f"At most {pages.MAX_DASHBOARDS} {label}"))
    return found


async def save_pages(
    payload: DashboardsDefinitionSaveIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardsOut:
    """The member's pages they may change become ``definition``'s, all at
    once: each page's name, scope, order and cards; a page without an id is
    the page of its name and scope (when only one is, and the file does not
    name it by its id) or else added; a page left out is deleted, when
    ``delete`` names exactly those.
    Nothing is written unless all of it holds. Pages that are no longer
    what was read (``read_digest``: another member's change meanwhile) are
    refused: 409."""

    workspace_id = workspace.workspace_id
    writer = workspace.role in WRITE_ROLES
    definition = payload.definition
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        held = await _pages(db, workspace, editable=True)
        now = await _as_definition(db, held)
        if definition_digest(now) != payload.read_digest:
            raise errors.dashboard_definition_stale()
        by_id = {dashboard.id: dashboard for dashboard in held}
        seen = {dashboard.id for dashboard in await _pages(db, workspace, editable=False)}

        problems: list[tuple[Location, str]] = []
        for index, page in enumerate(definition.pages):
            at: Location = ("definition", "pages", index)
            if page.id is not None and page.id not in by_id:
                problems.append(((*at, "id"), SHARED_READ_ONLY if page.id in seen else NOT_YOURS))
            if page.scope == "shared" and not writer:
                problems.append(((*at, "scope"), SHARED_FOR_EDITORS))
            elif page.scope == "personal" and page.id in by_id and by_id[page.id].owner_id is None:
                problems.append(((*at, "scope"), STAYS_SHARED))
        scopes = [page.scope for page in definition.pages]
        problems += _counted(scopes)
        if writer and "shared" not in scopes:
            problems.append((("definition", "pages"), LAST_SHARED))
        kept = {page.id: page.model_dump(mode="json")["cards"] for page in now.pages}
        problems += await _card_problems(db, workspace_id, definition, kept)
        named = {page.id for page in definition.pages if page.id is not None}
        matched, unclear = _by_name(
            [None if page.id is not None else (page.scope, page.name) for page in definition.pages],
            [dashboard for dashboard in held if dashboard.id not in named],
            which='add the "id" of the page this is',
        )
        problems += unclear
        ids = [
            page.id if page.id is not None else getattr(matched.get(index), "id", None)
            for index, page in enumerate(definition.pages)
        ]
        kept = {id_ for id_ in ids if id_ is not None}
        removed = [dashboard for dashboard in held if dashboard.id not in kept]
        if len(set(payload.delete)) != len(payload.delete) or set(payload.delete) != {
            dashboard.id for dashboard in removed
        }:
            names = ", ".join(f"“{dashboard.name}”" for dashboard in removed)
            problems.append(
                (
                    ("delete",),
                    f"Saving deletes {names}: name exactly those pages in delete"
                    if removed
                    else "Saving deletes no page: delete names none",
                )
            )
        if problems:
            raise errors.DashboardDefinitionInvalid(problems)

        for dashboard in removed:
            await db.delete(dashboard)
        read = {page.id: page for page in now.pages}
        position = {"shared": 0, "personal": 0}
        for page, page_id in zip(definition.pages, ids, strict=True):
            # Each scope's pages in the file's order.
            slot = position[page.scope]
            position[page.scope] += 1
            owner_id = None if page.scope == "shared" else workspace.actor_id
            dashboard = by_id.get(page_id) if page_id is not None else None
            list_ids: dict[str, UUID] = {}
            if dashboard is None:
                dashboard = Dashboard(
                    workspace_id=workspace_id, owner_id=owner_id, name=page.name, position=slot
                )
                db.add(dashboard)
                await db.flush()
            else:
                dashboard.name = page.name
                dashboard.owner_id = owner_id
                dashboard.position = slot
                # A page whose cards are as they were keeps them.
                before = read[dashboard.id].model_dump(mode="json")["cards"]
                if page.model_dump(mode="json")["cards"] == before:
                    continue
                list_ids = await _clear_cards(db, dashboard.id)
            cards, tiles = _card_rows(workspace_id, dashboard.id, _one(page), list_ids)
            db.add_all(cards)
            db.add_all(tiles)
        await db.flush()
        # The answer before the commit: when it fails, nothing is saved.
        out = await dashboards_out(workspace, db)
        await uow.commit()
    return out


def _plan_problems(payload: DashboardsImportIn) -> list[tuple[Location, str]]:
    """What does not hold in Import's plan: an index the file has no page
    for, a page planned twice or not at all, or every page skipped."""

    count = len(payload.definition.pages)
    problems: list[tuple[Location, str]] = []
    seen: set[int] = set()
    for at, step in enumerate(payload.pages):
        if step.index >= count:
            problems.append(
                (("pages", at, "index"), f"The file has {count} pages: no page {step.index}")
            )
        elif step.index in seen:
            problems.append((("pages", at, "index"), f"Page {step.index} is planned twice"))
        seen.add(step.index)
    missing = [index for index in range(count) if index not in seen]
    if missing:
        names = ", ".join(f"“{payload.definition.pages[index].name}”" for index in missing)
        problems.append((("pages",), f"Say what to do with {names}"))
    if not problems and all(step.mode == "skip" for step in payload.pages):
        problems.append((("pages",), "Every page is skipped: nothing is imported"))
    return problems


async def import_pages(
    payload: DashboardsImportIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardsOut:
    """Each page of the file as its plan says, all at once or not at all:
    ``add``: a new page, last of its scope, in the file's order; ``replace``:
    the page the member may change of the same name in that scope (only
    one) takes the file's page's name and cards, where it is; ``skip``: its
    cards' searches are not checked against the workspace (their shape is,
    as the whole file is read). No page is deleted."""

    workspace_id = workspace.workspace_id
    definition = payload.definition
    problems = _plan_problems(payload)
    if problems:
        raise errors.DashboardDefinitionInvalid(problems)
    plan = {step.index: step for step in payload.pages}
    # The file's pages imported, in its order, each with its scope.
    taken = [
        (index, page, plan[index].scope or page.scope)
        for index, page in enumerate(definition.pages)
        if plan[index].mode != "skip"
    ]
    if any(scope == "shared" for _, _, scope in taken) and workspace.role not in WRITE_ROLES:
        raise errors.workspace_editor_required()
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        replacing = {index for index, _, _ in taken if plan[index].mode == "replace"}
        named: list[tuple[str, str] | None] = [None] * len(definition.pages)
        for index, page, scope in taken:
            if index in replacing:
                named[index] = (scope, page.name)
        matched, unclear = _by_name(
            named,
            await _pages(db, workspace, editable=True) if replacing else [],
            which="rename one, so it is clear which one this replaces",
        )
        problems = list(unclear)
        unclear_at = {where[2] for where, _ in unclear}
        for at, step in enumerate(payload.pages):
            if step.index in replacing and step.index not in matched.keys() | unclear_at:
                scope, name = named[step.index] or ("", "")
                which = "shared page" if scope == "shared" else "page of your own"
                problems.append(
                    (("pages", at, "mode"), f"There is no {which} “{name}” to replace: add it")
                )
        new = [scope for index, _, scope in taken if index not in replacing]
        for scope, owner_id in (("shared", None), ("personal", workspace.actor_id)):
            held = await pages.held_dashboards(db, workspace_id, owner_id)
            if held + new.count(scope) > pages.MAX_DASHBOARDS:
                raise errors.dashboard_limit(pages.MAX_DASHBOARDS)
        for index, page, _ in taken:
            for where, message in await _problems(db, workspace_id, _one(page)):
                problems.append((("definition", "pages", index, *where), message))
        if problems:
            raise errors.DashboardDefinitionInvalid(problems)
        for index, page, scope in taken:
            if index in matched:
                # The page of its name, where it is, with the file's cards.
                dashboard = matched[index]
                dashboard.name = page.name
                list_ids = await _clear_cards(db, dashboard.id)
                cards, tiles = _card_rows(workspace_id, dashboard.id, _one(page), list_ids)
                db.add_all(cards)
                db.add_all(tiles)
                await db.flush()
                continue
            owner_id = None if scope == "shared" else workspace.actor_id
            dashboard = Dashboard(
                workspace_id=workspace_id,
                owner_id=owner_id,
                name=page.name,
                position=await pages.end_position(db, workspace_id, owner_id),
            )
            db.add(dashboard)
            await db.flush()
            cards, tiles = _card_rows(workspace_id, dashboard.id, _one(page))
            db.add_all(cards)
            db.add_all(tiles)
            await db.flush()
        # The answer before the commit: when it fails, nothing is imported.
        out = await dashboards_out(workspace, db)
        await uow.commit()
    return out
