"""A dashboard page as JSON: what Export writes and Edit JSON shows
(``export_dashboard``), Edit JSON's Save (``save_definition``: the page's
name and every card at once, or nothing) and Import (``import_dashboard``: a
new page, never one that exists).

Every search a definition holds is read and put together as the Things page
would run it before anything is written: one that does not read, names a list
that is not here (a list goes by its name) or a date that is none, or a field
that is not the price or a number field, comes back as a
``DashboardDefinitionInvalid`` naming where it is in what was given
(``("definition", "cards", 2, "query")``), all of them at once. Save
overwrites only the page the editor was given: one changed meanwhile is
``dashboard.definition_stale``.

A built-in card (``{"kind": "builtin", "builtin_key": ...}``, as exports made
before 0031 have them) is read as the query card it is now (``builtins``);
an export writes every card as the card it is shown as, so never one.
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit import uuid7
from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors, thing_query
from app.application.dashboard import aggregates, builtins, pages
from app.application.dashboard.cards import (
    WRITE_ROLES,
    card_outs,
    card_rows,
    card_tiles,
    chart_content,
    dashboard_out,
    editable_dashboard,
    field_catalog,
    lock_workspace,
    tile_rows,
    visible_dashboard,
)
from app.contracts.dashboard import (
    DEFINITION_VERSION,
    BuiltinCardDef,
    ChartCardDef,
    DashboardCardsOut,
    DashboardDefinition,
    DashboardDefinitionSaveIn,
    DashboardImportIn,
    DashboardPageOut,
    GroupCardDef,
    QueryCardDef,
    TileIn,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import Dashboard, DashboardCard, DashboardTile

FIELD_INVALID = "A card adds up, averages or ranks by price or a number field (class.field)"

Location = tuple[str | int, ...]


async def export_dashboard(
    dashboard_id: UUID, workspace: OperationContext, db: AsyncSession
) -> DashboardDefinition:
    """The page as its definition: any member who sees it may export it."""

    dashboard = await visible_dashboard(db, workspace, dashboard_id)
    return await _definition(db, dashboard, await card_rows(db, dashboard.id))


def _from_builtin(card: BuiltinCardDef, windows: builtins.Windows) -> QueryCardDef:
    made = builtins.builtin_card(card.builtin_key, windows)
    return QueryCardDef(
        kind="query",
        query=made.query,
        aggregate=made.aggregate,
        field=made.field,
        top_n=made.top_n,
        title=made.title,
        column=card.column or made.column,
        span=card.span,
        hidden=card.hidden,
    )


def editable(definition: DashboardDefinition, windows: builtins.Windows) -> DashboardDefinition:
    """The definition with each built-in card the query card it is now."""

    if not any(isinstance(card, BuiltinCardDef) for card in definition.cards):
        return definition
    return definition.model_copy(
        update={
            "cards": [
                _from_builtin(card, windows) if isinstance(card, BuiltinCardDef) else card
                for card in definition.cards
            ]
        }
    )


async def _definition(
    db: AsyncSession, dashboard: Dashboard, rows: list[DashboardCard]
) -> DashboardDefinition:
    tiles = await card_tiles(db, rows)
    windows = (
        await builtins.windows(db, dashboard.workspace_id)
        if any(row.kind == "builtin" for row in rows)
        else (0, 0)
    )
    cards: list[QueryCardDef | GroupCardDef | ChartCardDef] = []
    for row in rows:
        common = {"column": row.column, "span": row.span, "hidden": row.hidden}
        if row.kind == "builtin":
            builtin = BuiltinCardDef(kind="builtin", builtin_key=row.builtin_key, **common)
            cards.append(_from_builtin(builtin, windows))
            continue
        shown = {"title": row.title, "click_through": row.click_through, **common}
        if row.kind == "query":
            cards.append(
                QueryCardDef(
                    kind="query",
                    query=row.query or "",
                    aggregate=row.aggregate,
                    field=row.field,
                    top_n=row.top_n,
                    **shown,
                )
            )
        elif row.kind == "group":
            cards.append(
                GroupCardDef(
                    kind="group",
                    tiles=[
                        TileIn(
                            label=tile.label,
                            query=tile.query,
                            aggregate=tile.aggregate,
                            field=tile.field,
                            tone=tile.tone,
                            note=tile.note,
                            note_query=tile.note_query,
                        )
                        for tile in tiles[row.id]
                    ],
                    **shown,
                )
            )
        else:
            cards.append(
                ChartCardDef(
                    kind="chart",
                    query=row.query or "",
                    aggregate=row.aggregate,
                    field=row.field,
                    by=row.chart_by,
                    step=row.chart_step,
                    steps=row.chart_steps,
                    **shown,
                )
            )
    return DashboardDefinition(version=DEFINITION_VERSION, name=dashboard.name, cards=cards)


async def _problems(
    db: AsyncSession, workspace_id: UUID, definition: DashboardDefinition
) -> list[tuple[Location, str]]:
    """Every search that does not read and every field that is not the price
    or a number field, where it is."""

    searches: list[tuple[Location, str]] = []
    fields: list[tuple[Location, str]] = []
    for index, card in enumerate(definition.cards):
        at: Location = ("cards", index)
        if isinstance(card, GroupCardDef):
            for number, tile in enumerate(card.tiles):
                tile_at = (*at, "tiles", number)
                searches.append(((*tile_at, "query"), tile.query))
                if tile.note_query is not None:
                    searches.append(((*tile_at, "note_query"), tile.note_query))
                if tile.field is not None:
                    fields.append(((*tile_at, "field"), tile.field))
        elif isinstance(card, QueryCardDef | ChartCardDef):
            searches.append(((*at, "query"), card.query))
            if card.field is not None:
                fields.append(((*at, "field"), card.field))

    problems: list[tuple[Location, str]] = []
    reader = aggregates.Searches(db, workspace_id)
    for at, query in searches:
        try:
            await reader.ids(query)
        except thing_query.QueryError as error:
            problems.append((at, error.message))
    catalog = await field_catalog(db, workspace_id, *(path for _at, path in fields))
    for at, path in fields:
        if aggregates.find_field(catalog, path) is None:
            problems.append((at, FIELD_INVALID))
    # In the definition's order: by card, then tile, then key.
    return sorted(
        problems,
        key=lambda problem: [
            (0, part, "") if isinstance(part, int) else (1, 0, part) for part in problem[0]
        ],
    )


async def _checked(
    db: AsyncSession, workspace_id: UUID, definition: DashboardDefinition, *at: str
) -> None:
    """``at``: where the definition is in what the command was given."""

    problems = await _problems(db, workspace_id, definition)
    if problems:
        raise errors.DashboardDefinitionInvalid(
            [((*at, *where), message) for where, message in problems]
        )


def _card_rows(
    workspace_id: UUID,
    dashboard_id: UUID,
    definition: DashboardDefinition,
    list_ids: dict[str, UUID] | None = None,
) -> tuple[list[DashboardCard], list[DashboardTile]]:
    """``list_ids``: the list a card 0030 made from a list card was, by its
    search; a ``query`` card of that search keeps it (for 0030's downgrade,
    as ``update_card`` keeps it while the search stays)."""

    list_ids = dict(list_ids or {})
    cards: list[DashboardCard] = []
    tiles: list[DashboardTile] = []
    for position, card in enumerate(definition.cards):
        common = {
            "workspace_id": workspace_id,
            "dashboard_id": dashboard_id,
            "position": position,
            "span": card.span.value,
            "hidden": card.hidden,
        }
        # ``editable`` made every built-in card a query card.
        assert not isinstance(card, BuiltinCardDef)
        common["column"] = card.column.value
        if isinstance(card, QueryCardDef):
            cards.append(
                DashboardCard(
                    kind="query",
                    query=card.query,
                    list_id=list_ids.pop(card.query, None),
                    aggregate=card.aggregate.value,
                    field=card.field,
                    top_n=card.top_n,
                    title=card.title,
                    click_through=card.click_through,
                    **common,
                )
            )
        elif isinstance(card, GroupCardDef):
            row = DashboardCard(
                id=uuid7(),
                kind="group",
                title=card.title,
                click_through=card.click_through,
                **common,
            )
            cards.append(row)
            tiles.extend(tile_rows(workspace_id, row.id, card.tiles))
        else:
            row = DashboardCard(kind="chart", **common)
            chart_content(row, card)
            cards.append(row)
    return cards, tiles


async def save_definition(
    dashboard_id: UUID,
    payload: DashboardDefinitionSaveIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardsOut:
    """The page's name and cards become the definition's, all at once: its
    cards that are not in it go (built-in ones too), and nothing is written
    unless all of it holds. A page that is no longer the one the editor read
    (another member's card added, moved or changed, the page renamed) is
    refused, so nothing of theirs is lost."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_workspace(db, workspace_id)
        dashboard = await editable_dashboard(db, workspace, dashboard_id)
        rows = await card_rows(db, dashboard.id)
        now = await _definition(db, dashboard, rows)
        windows = await builtins.windows(db, workspace_id)
        read = editable(payload.read, windows)
        if now.model_dump(mode="json") != read.model_dump(mode="json"):
            raise errors.dashboard_definition_stale()
        definition = editable(payload.definition, windows)
        await _checked(db, workspace_id, definition, "definition")
        list_ids = {
            row.query: row.list_id
            for row in reversed(rows)
            if row.kind == "query" and row.query and row.list_id
        }
        held = select(DashboardCard.id).where(DashboardCard.dashboard_id == dashboard.id)
        await db.execute(delete(DashboardTile).where(DashboardTile.card_id.in_(held)))
        await db.execute(delete(DashboardCard).where(DashboardCard.dashboard_id == dashboard.id))
        dashboard.name = definition.name
        cards, tiles = _card_rows(workspace_id, dashboard.id, definition, list_ids)
        db.add_all(cards)
        db.add_all(tiles)
        await db.flush()
        out = DashboardCardsOut(
            dashboard=dashboard_out(workspace, dashboard),
            cards=await card_outs(db, workspace_id, cards),
            can_edit=True,
        )
        await uow.commit()
        return out


async def import_dashboard(
    payload: DashboardImportIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardPageOut:
    """A new page of the definition, last of its scope."""

    workspace_id = workspace.workspace_id
    shared = payload.scope == "shared"
    if shared and workspace.role not in WRITE_ROLES:
        raise errors.workspace_editor_required()
    owner_id = None if shared else workspace.actor_id
    async with uow_factory() as uow:
        await lock_workspace(db, workspace_id)
        if await pages.held_dashboards(db, workspace_id, owner_id) >= pages.MAX_DASHBOARDS:
            raise errors.dashboard_limit(pages.MAX_DASHBOARDS)
        definition = editable(payload.definition, await builtins.windows(db, workspace_id))
        await _checked(db, workspace_id, definition, "definition")
        dashboard = Dashboard(
            workspace_id=workspace_id,
            owner_id=owner_id,
            name=definition.name,
            position=await pages.end_position(db, workspace_id, owner_id),
        )
        db.add(dashboard)
        await db.flush()
        cards, tiles = _card_rows(workspace_id, dashboard.id, definition)
        db.add_all(cards)
        db.add_all(tiles)
        await db.flush()
        out = dashboard_out(workspace, dashboard)
        await uow.commit()
        return out
