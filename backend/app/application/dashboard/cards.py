"""A workspace's dashboards and their cards.

A workspace has shared dashboards, seen by every member and changed by its
owners and editors, and each member may have their own, seen and changed by
them alone. The first time a workspace's dashboards are read it gets one
shared dashboard, "Home", of the default cards: the Counts group, then the
query cards of ``home``.

A card sits in the wide or the narrow column, or across the row (``span``);
it is a search's Things counted, added up, averaged, ranked, listed or shown
in a format (``query``), a group of tiles, or a chart. Changes to a
workspace's cards take its row lock, one at a time.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID

from inator_backend_kit import uuid7
from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors, thing_query
from app.application.dashboard import aggregates, charts, home
from app.application.settings.commands import default_currency
from app.application.things.queries import reader_today
from app.contracts.dashboard import (
    DASHBOARD_CARDS_MAX,
    CardAggregate,
    CardColumn,
    CardSpan,
    ChartBy,
    ChartCardIn,
    ChartContentIn,
    ChartPreviewOut,
    ChartStep,
    DashboardCardOut,
    DashboardCardPatch,
    DashboardCardPreviewOut,
    DashboardCardsOut,
    DashboardLayoutIn,
    DashboardPageOut,
    DashboardsOut,
    DuplicateCardIn,
    GroupCardIn,
    GroupContentIn,
    GroupPreviewOut,
    QueryCardIn,
    TileIn,
    check_shape,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    Dashboard,
    DashboardCard,
    DashboardLastOpened,
    DashboardTile,
)

# The cards a dashboard holds at most.
MAX_CARDS = DASHBOARD_CARDS_MAX
WRITE_ROLES = frozenset({"owner", "editor"})
HOME = "Home"
# A query card without a title of its own.
UNTITLED = "Things"
# How long a dashboard's figures may take before a card says it is slow.
STATEMENT_TIMEOUT = "3s"

# The default Counts group: label, query, tone, note, note_query.
COUNTS_TILES = (
    ("Things", "", None, "+{n} this week", "added>-7d"),
    # Places: the Things that hold Things.
    ("Places", "has:children", None, "{n} top level", "has:children !place"),
    ("Wanted", "status:wanted", "brand", "to get later", None),
    ("Gone", "status:gone", None, "sold, given, thrown", None),
)


def _key(card: DashboardCard) -> str:
    return str(card.id)


async def lock_dashboards(db: AsyncSession, workspace_id: UUID) -> None:
    """Serialise one workspace's dashboard writes, until the transaction ends.

    Every dashboard write takes it before reading what it changes (the page
    limits, the last shared page, a page's cards). On PostgreSQL it is an
    advisory lock only these writers ask for, not a lock on the workspace's
    row: a page opened or an import being saved leaves Things, lists and
    everything else that refers to the workspace (and the tree lock, which
    does lock that row) alone, and none of them holds up a dashboard write.
    SQLite (tests) takes none; it runs no concurrent writers in production.
    """

    if db.get_bind().dialect.name == "postgresql":
        key = func.hashtextextended(f"thinginator.dashboards:{workspace_id}", 0)
        await db.execute(select(func.pg_advisory_xact_lock(key)))


async def _default_cards(db: AsyncSession, dashboard: Dashboard) -> None:
    """A new shared dashboard's cards: the Counts group, then the built-in ones' query cards."""

    counts = DashboardCard(
        id=uuid7(),
        workspace_id=dashboard.workspace_id,
        dashboard_id=dashboard.id,
        kind="group",
        position=0,
        column=CardColumn.WIDE.value,
        span=CardSpan.ROW.value,
    )
    db.add(counts)
    for position, (label, query, tone, note, note_query) in enumerate(COUNTS_TILES):
        db.add(
            DashboardTile(
                workspace_id=dashboard.workspace_id,
                card_id=counts.id,
                position=position,
                label=label,
                query=query,
                aggregate="count",
                tone=tone,
                note=note,
                note_query=note_query,
            )
        )
    for position, made in enumerate(home.HOME_CARDS, start=1):
        db.add(
            DashboardCard(
                workspace_id=dashboard.workspace_id,
                dashboard_id=dashboard.id,
                kind="query",
                query=made.query,
                aggregate=made.aggregate.value,
                field=made.field,
                top_n=made.top_n,
                title=made.title,
                icon=made.icon,
                position=position,
                column=made.column.value,
            )
        )


def _can_edit(workspace: OperationContext, dashboard: Dashboard) -> bool:
    if dashboard.owner_id is None:
        return workspace.role in WRITE_ROLES
    return dashboard.owner_id == workspace.actor_id


def dashboard_out(workspace: OperationContext, dashboard: Dashboard) -> DashboardPageOut:
    return DashboardPageOut(
        id=dashboard.id,
        name=dashboard.name,
        scope="shared" if dashboard.owner_id is None else "personal",
        can_edit=_can_edit(workspace, dashboard),
    )


def _seen(workspace: OperationContext):
    """The member's dashboards: the shared ones and their own."""

    return (Dashboard.workspace_id == workspace.workspace_id) & (
        Dashboard.owner_id.is_(None) | (Dashboard.owner_id == workspace.actor_id)
    )


async def visible_dashboard(
    db: AsyncSession, workspace: OperationContext, dashboard_id: UUID
) -> Dashboard:
    """The dashboard if the member sees it; another member's own reads as none."""

    found = (
        await db.execute(select(Dashboard).where(_seen(workspace), Dashboard.id == dashboard_id))
    ).scalar_one_or_none()
    if found is None:
        raise errors.dashboard_not_found()
    return found


async def editable_dashboard(
    db: AsyncSession, workspace: OperationContext, dashboard_id: UUID
) -> Dashboard:
    dashboard = await visible_dashboard(db, workspace, dashboard_id)
    if not _can_edit(workspace, dashboard):
        raise errors.workspace_editor_required()
    return dashboard


async def _ensure_home(db: AsyncSession, workspace_id: UUID) -> None:
    """A workspace without a shared dashboard gets "Home", of the default cards."""

    def has_shared():
        return select(Dashboard.id).where(
            Dashboard.workspace_id == workspace_id, Dashboard.owner_id.is_(None)
        )

    if (await db.execute(has_shared().limit(1))).first() is not None:
        return
    await lock_dashboards(db, workspace_id)
    if (await db.execute(has_shared().limit(1))).first() is not None:
        return
    home = Dashboard(workspace_id=workspace_id, owner_id=None, name=HOME, position=0)
    db.add(home)
    await db.flush()
    await _default_cards(db, home)
    await db.flush()


async def list_dashboards(
    workspace: OperationContext, db: AsyncSession, uow_factory: UnitOfWorkFactory
) -> DashboardsOut:
    async with uow_factory() as uow:
        await _ensure_home(db, workspace.workspace_id)
        await uow.commit()
    return await dashboards_out(workspace, db)


async def dashboards_out(workspace: OperationContext, db: AsyncSession) -> DashboardsOut:
    """The pages the member sees, as the session has them: a command that
    changed them builds this before its commit (a failure here then saves
    nothing), so it never opens a unit of work of its own."""

    found = list(
        (
            await db.execute(
                select(Dashboard)
                .where(_seen(workspace))
                .order_by(Dashboard.owner_id.is_not(None), Dashboard.position, Dashboard.id)
            )
        )
        .scalars()
        .all()
    )
    last = (
        await db.execute(
            select(DashboardLastOpened.dashboard_id).where(
                DashboardLastOpened.workspace_id == workspace.workspace_id,
                DashboardLastOpened.user_id == workspace.actor_id,
            )
        )
    ).scalar_one_or_none()
    return DashboardsOut(
        dashboards=[dashboard_out(workspace, dashboard) for dashboard in found],
        last_id=last if any(dashboard.id == last for dashboard in found) else None,
        can_add_shared=workspace.role in WRITE_ROLES,
    )


async def card_rows(db: AsyncSession, dashboard_id: UUID) -> list[DashboardCard]:
    return list(
        (
            await db.execute(
                select(DashboardCard)
                .where(DashboardCard.dashboard_id == dashboard_id)
                .order_by(DashboardCard.position, DashboardCard.id)
            )
        )
        .scalars()
        .all()
    )


async def card_tiles(
    db: AsyncSession, cards: list[DashboardCard]
) -> dict[UUID, list[DashboardTile]]:
    ids = [card.id for card in cards if card.kind == "group"]
    by_card: dict[UUID, list[DashboardTile]] = {card_id: [] for card_id in ids}
    if ids:
        for tile in (
            await db.execute(
                select(DashboardTile)
                .where(DashboardTile.card_id.in_(ids))
                .order_by(DashboardTile.position, DashboardTile.id)
            )
        ).scalars():
            by_card[tile.card_id].append(tile)
    return by_card


async def field_catalog(db: AsyncSession, workspace_id: UUID, *paths: str | None):
    if any(aggregates.names_field(path) for path in paths):
        return await thing_query.load_catalog(db, workspace_id)
    return thing_query.Catalog()


def _checked_field(catalog: thing_query.Catalog, path: str | None) -> aggregates.CardField | None:
    if path is None:
        return None
    found = aggregates.find_field(catalog, path)
    if found is None:
        raise errors.dashboard_field_invalid()
    return found


class _Reading:
    """What a request reads its cards with: the searches, each read once,
    the catalog where a field is named, the default currency, the reader's
    day, and whether a slow card is cut short (a GET on PostgreSQL)."""

    def __init__(
        self, searches, catalog, currency: str, guarded: bool, today: date | None = None
    ) -> None:
        self.searches = searches
        self.catalog = catalog
        self.currency = currency
        self.guarded = guarded
        self.today = reader_today(today)

    async def result(
        self, query: str, aggregate: CardAggregate, path: str | None, top_n: int | None
    ) -> dict:
        field = aggregates.find_field(self.catalog, path) if path else None

        async def compute() -> dict:
            return await aggregates.card_result(
                self.searches,
                query,
                aggregate,
                field,
                top_n,
                default_currency=self.currency,
                today=self.today,
            )

        return await self._guard(compute)

    async def chart(
        self, query: str, path: str | None, by: ChartBy, step: ChartStep, steps: int
    ) -> dict:
        field = aggregates.find_field(self.catalog, path) if path else None
        if path and field is None:
            return {"error": "field"}

        async def compute() -> dict:
            return await charts.chart_result(
                self.searches,
                query,
                by=by,
                step=step,
                steps=steps,
                field=field,
                default_currency=self.currency,
            )

        return await self._guard(compute)

    async def _guard(self, compute) -> dict:
        if not self.guarded:
            return await compute()
        try:
            # A card that times out cancels its own savepoint, not the others.
            async with self.searches.db.begin_nested():
                return await compute()
        except DBAPIError as error:
            if "statement timeout" not in str(error.orig):
                raise
            return {"error": "slow"}


async def _reading(
    db: AsyncSession,
    workspace_id: UUID,
    cards: list[DashboardCard],
    tiles: dict[UUID, list[DashboardTile]],
    *,
    guarded: bool = False,
    today: date | None = None,
) -> _Reading:
    paths = [card.field for card in cards] + [
        tile.field for group in tiles.values() for tile in group
    ]
    guarded = guarded and db.get_bind().dialect.name == "postgresql"
    if guarded:
        await db.execute(text(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"))
    return _Reading(
        aggregates.Searches(db, workspace_id),
        await field_catalog(db, workspace_id, *paths),
        await default_currency(db, workspace_id),
        guarded,
        today,
    )


def _field_label(reading: _Reading, path: str | None) -> tuple[str | None, str | None]:
    field = aggregates.find_field(reading.catalog, path) if path else None
    return (field.label, field.unit) if field else (None, None)


async def _tile_out(reading: _Reading, tile: DashboardTile) -> dict:
    result = await reading.result(tile.query, CardAggregate(tile.aggregate), tile.field, None)
    note_count = None
    if tile.note_query is not None:
        note = await reading.result(tile.note_query, CardAggregate.COUNT, None, None)
        note_count = note.get("things")
    return {
        "id": tile.id,
        "label": tile.label,
        "query": tile.query,
        "aggregate": tile.aggregate,
        "field": tile.field,
        "field_label": _field_label(reading, tile.field)[0],
        "tone": tile.tone,
        "note": tile.note,
        "note_query": tile.note_query,
        "note_count": note_count,
        "result": result,
    }


async def _card_out(
    reading: _Reading, card: DashboardCard, tiles: dict[UUID, list[DashboardTile]]
) -> DashboardCardOut:
    query, field, top_n, title = card.query, card.field, card.top_n, card.title
    aggregate = CardAggregate(card.aggregate) if card.aggregate else None
    common = {
        "key": _key(card),
        "kind": card.kind,
        "id": card.id,
        "column": card.column,
        "span": card.span,
        "click_through": card.click_through,
        "hidden": card.hidden,
        "icon": card.icon,
    }
    if card.kind == "group":
        return DashboardCardOut(
            **common,
            title=title,
            tiles=[await _tile_out(reading, tile) for tile in tiles.get(card.id, [])],
        )
    assert aggregate is not None
    label, unit = _field_label(reading, field)
    if card.kind == "chart":
        by, step = ChartBy(card.chart_by), ChartStep(card.chart_step)
        steps = card.chart_steps or 1
        return DashboardCardOut(
            **common,
            query=query,
            aggregate=aggregate,
            field=field,
            field_label=label,
            unit=unit,
            title=title or UNTITLED,
            chart_by=by,
            chart_step=step,
            chart_steps=steps,
            chart=await reading.chart(query or "", field, by, step, steps),
        )
    return DashboardCardOut(
        **common,
        query=query,
        aggregate=aggregate,
        field=field,
        field_label=label,
        unit=unit,
        top_n=top_n,
        title=title or UNTITLED,
        result=await reading.result(query or "", aggregate, field, top_n),
    )


async def card_outs(
    db: AsyncSession,
    workspace_id: UUID,
    cards: list[DashboardCard],
    *,
    guarded: bool = False,
    today: date | None = None,
) -> list[DashboardCardOut]:
    tiles = await card_tiles(db, cards)
    reading = await _reading(db, workspace_id, cards, tiles, guarded=guarded, today=today)
    return [await _card_out(reading, card, tiles) for card in cards]


async def list_cards(
    dashboard_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    today: date | None = None,
) -> DashboardCardsOut:
    """``today``: the reader's day, as ``GET /dashboard`` takes it (``reader_today``)."""

    dashboard = await visible_dashboard(db, workspace, dashboard_id)
    cards = await card_rows(db, dashboard.id)
    return DashboardCardsOut(
        dashboard=dashboard_out(workspace, dashboard),
        cards=await card_outs(db, workspace.workspace_id, cards, guarded=True, today=today),
        can_edit=_can_edit(workspace, dashboard),
    )


async def preview_card(
    payload: QueryCardIn,
    workspace: OperationContext,
    db: AsyncSession,
    today: date | None = None,
) -> DashboardCardPreviewOut:
    workspace_id = workspace.workspace_id
    catalog = await field_catalog(db, workspace_id, payload.field)
    field = _checked_field(catalog, payload.field)
    reading = _Reading(
        aggregates.Searches(db, workspace_id),
        catalog,
        await default_currency(db, workspace_id),
        guarded=False,
        today=today,
    )
    result = await reading.result(payload.query, payload.aggregate, payload.field, payload.top_n)
    return DashboardCardPreviewOut(
        field_label=field.label if field else None,
        unit=field.unit if field else None,
        title=payload.title or UNTITLED,
        result=result,
    )


async def preview_chart(
    payload: ChartContentIn, workspace: OperationContext, db: AsyncSession
) -> ChartPreviewOut:
    """What a chart would show, as it is being edited."""

    workspace_id = workspace.workspace_id
    catalog = await field_catalog(db, workspace_id, payload.field)
    field = _checked_field(catalog, payload.field)
    reading = _Reading(
        aggregates.Searches(db, workspace_id),
        catalog,
        await default_currency(db, workspace_id),
        guarded=False,
    )
    chart = await reading.chart(
        payload.query, payload.field, payload.by, payload.step, payload.steps
    )
    return ChartPreviewOut(
        field_label=field.label if field else None,
        unit=field.unit if field else None,
        title=payload.title or UNTITLED,
        chart=chart,
    )


def chart_content(card: DashboardCard, payload: ChartContentIn) -> None:
    card.query, card.aggregate, card.field = payload.query, payload.aggregate, payload.field
    card.chart_by, card.chart_step = payload.by.value, payload.step.value
    card.chart_steps = payload.steps
    card.title, card.click_through = payload.title, payload.click_through
    card.icon = payload.icon


async def create_chart(
    dashboard_id: UUID,
    payload: ChartCardIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        dashboard = await editable_dashboard(db, workspace, dashboard_id)
        await _check_query(db, workspace_id, payload.query)
        _checked_field(await field_catalog(db, workspace_id, payload.field), payload.field)
        if await _held(db, dashboard.id) >= MAX_CARDS:
            raise errors.dashboard_card_limit(MAX_CARDS)
        card = DashboardCard(
            workspace_id=workspace_id,
            dashboard_id=dashboard.id,
            kind="chart",
            column=payload.column.value,
            span=payload.span.value,
            position=await _end(db, dashboard.id),
            hidden=False,
        )
        chart_content(card, payload)
        db.add(card)
        await db.flush()
        (result,) = await card_outs(db, workspace_id, [card])
        await uow.commit()
        return result


async def save_chart(
    card_id: UUID,
    payload: ChartContentIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardOut:
    """A chart's search, measure, periods, title and click-through, all at once."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        card = await _owned_card(db, workspace, card_id)
        if card.kind != "chart":
            raise errors.dashboard_card_shape("Only a chart has periods")
        await _check_query(db, workspace_id, payload.query)
        _checked_field(await field_catalog(db, workspace_id, payload.field), payload.field)
        chart_content(card, payload)
        await db.flush()
        (result,) = await card_outs(db, workspace_id, [card])
        await uow.commit()
        return result


async def preview_group(
    payload: GroupCardIn, workspace: OperationContext, db: AsyncSession
) -> GroupPreviewOut:
    """What a group would show, its tiles as they are being edited."""

    workspace_id = workspace.workspace_id
    tiles = tile_rows(workspace_id, None, payload.tiles)
    catalog = await field_catalog(db, workspace_id, *(tile.field for tile in tiles))
    for tile in tiles:
        _checked_field(catalog, tile.field)
    reading = _Reading(
        aggregates.Searches(db, workspace_id),
        catalog,
        await default_currency(db, workspace_id),
        guarded=False,
    )
    outs = [await _tile_out(reading, tile) for tile in tiles]
    for out in outs:
        del out["id"]
    return GroupPreviewOut(title=payload.title, tiles=outs)


def tile_rows(workspace_id: UUID, card_id: UUID | None, tiles: list[TileIn]) -> list[DashboardTile]:
    return [
        DashboardTile(
            workspace_id=workspace_id,
            card_id=card_id,
            position=position,
            label=tile.label,
            query=tile.query,
            aggregate=tile.aggregate,
            field=tile.field,
            tone=tile.tone,
            note=tile.note,
            note_query=tile.note_query,
        )
        for position, tile in enumerate(tiles)
    ]


async def _check_tiles(db: AsyncSession, workspace_id: UUID, tiles: list[TileIn]) -> None:
    """Every tile's searches read and its field is the price or a number field;
    the error names the tile."""

    searches = aggregates.Searches(db, workspace_id)
    catalog = await field_catalog(db, workspace_id, *(tile.field for tile in tiles))
    for index, tile in enumerate(tiles):
        for part, query in (("query", tile.query), ("note_query", tile.note_query)):
            if query is None:
                continue
            try:
                await searches.read(query)
            except thing_query.QueryError as error:
                raise errors.tile_query_invalid(
                    f"{tile.label}: {error.message}", index, part, error.start, error.end
                ) from None
        _checked_field(catalog, tile.field)


async def _check_query(db: AsyncSession, workspace_id: UUID, query: str) -> None:
    """A card's search reads now (a list it names may go later: the card then says so)."""

    try:
        await aggregates.Searches(db, workspace_id).read(query)
    except thing_query.QueryError as error:
        raise errors.query_invalid(error.message, error.start, error.end) from None


async def _held(db: AsyncSession, dashboard_id: UUID) -> int:
    return (
        await db.execute(select(func.count()).where(DashboardCard.dashboard_id == dashboard_id))
    ).scalar_one()


async def _end(db: AsyncSession, dashboard_id: UUID) -> int:
    return (
        await db.execute(
            select(func.coalesce(func.max(DashboardCard.position) + 1, 0)).where(
                DashboardCard.dashboard_id == dashboard_id
            )
        )
    ).scalar_one()


async def create_card(
    dashboard_id: UUID,
    payload: QueryCardIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    today: date | None = None,
) -> DashboardCardOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        dashboard = await editable_dashboard(db, workspace, dashboard_id)
        await _check_query(db, workspace_id, payload.query)
        _checked_field(await field_catalog(db, workspace_id, payload.field), payload.field)
        if await _held(db, dashboard.id) >= MAX_CARDS:
            raise errors.dashboard_card_limit(MAX_CARDS)
        card = DashboardCard(
            workspace_id=workspace_id,
            dashboard_id=dashboard.id,
            kind="query",
            query=payload.query,
            aggregate=payload.aggregate.value,
            field=payload.field,
            top_n=payload.top_n,
            title=payload.title,
            icon=payload.icon,
            column=payload.column.value,
            span=payload.span.value,
            click_through=payload.click_through,
            position=await _end(db, dashboard.id),
            hidden=False,
        )
        db.add(card)
        await db.flush()
        (result,) = await card_outs(db, workspace_id, [card], today=today)
        await uow.commit()
        return result


async def create_group(
    dashboard_id: UUID,
    payload: GroupCardIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        dashboard = await editable_dashboard(db, workspace, dashboard_id)
        await _check_tiles(db, workspace_id, payload.tiles)
        if await _held(db, dashboard.id) >= MAX_CARDS:
            raise errors.dashboard_card_limit(MAX_CARDS)
        card = DashboardCard(
            id=uuid7(),
            workspace_id=workspace_id,
            dashboard_id=dashboard.id,
            kind="group",
            title=payload.title,
            icon=payload.icon,
            column=payload.column.value,
            span=payload.span.value,
            click_through=payload.click_through,
            position=await _end(db, dashboard.id),
            hidden=False,
        )
        db.add(card)
        db.add_all(tile_rows(workspace_id, card.id, payload.tiles))
        await db.flush()
        (result,) = await card_outs(db, workspace_id, [card])
        await uow.commit()
        return result


async def _owned_card(
    db: AsyncSession, workspace: OperationContext, card_id: UUID
) -> DashboardCard:
    """The card, locked, on a dashboard the member may change.

    The workspace's dashboard lock comes first, as for every other dashboard
    write: a card write and a page write (layout, Edit JSON, Edit all, a
    card deleted) then never wait on each other's rows in opposite orders,
    and an Edit JSON save made from the page before an edit sees the edit
    and is refused, instead of replacing the card it just changed."""

    await lock_dashboards(db, workspace.workspace_id)
    card = (
        await db.execute(
            select(DashboardCard)
            .where(
                DashboardCard.workspace_id == workspace.workspace_id, DashboardCard.id == card_id
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if card is None:
        raise errors.dashboard_card_not_found()
    try:
        await editable_dashboard(db, workspace, card.dashboard_id)
    except errors.NotFoundError:
        # On another member's own dashboard: as if there were none.
        raise errors.dashboard_card_not_found() from None
    return card


async def _seen_card(db: AsyncSession, workspace: OperationContext, card_id: UUID) -> DashboardCard:
    """The card, on a dashboard the member sees, after the workspace's
    dashboard lock (as ``_owned_card``); it is read, not changed."""

    await lock_dashboards(db, workspace.workspace_id)
    card = (
        await db.execute(
            select(DashboardCard).where(
                DashboardCard.workspace_id == workspace.workspace_id, DashboardCard.id == card_id
            )
        )
    ).scalar_one_or_none()
    if card is None:
        raise errors.dashboard_card_not_found()
    try:
        await visible_dashboard(db, workspace, card.dashboard_id)
    except errors.NotFoundError:
        raise errors.dashboard_card_not_found() from None
    return card


async def update_card(
    card_id: UUID,
    payload: DashboardCardPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    today: date | None = None,
) -> DashboardCardOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        card = await _owned_card(db, workspace, card_id)
        sent = payload.model_fields_set
        figures = [
            name
            for name in ("query", "aggregate", "field", "top_n")
            if name in sent and getattr(payload, name) is not None
        ]
        if card.kind != "query" and figures:
            # A chart's and a group's are saved whole (PUT .../chart, .../group).
            raise errors.dashboard_card_shape(
                f"A {card.kind} has no {', '.join(figures)} of its own here: "
                f"save it with PUT /dashboard-cards/{{id}}/{card.kind}"
            )
        if "click_through" in sent and payload.click_through is not None:
            card.click_through = payload.click_through
        if "title" in sent:
            card.title = payload.title
        if "icon" in sent:
            card.icon = payload.icon
        if card.kind == "query":
            aggregate = CardAggregate(card.aggregate)
            field, top_n = card.field, card.top_n
            if "aggregate" in sent and payload.aggregate is not None:
                # An aggregate sent alone takes no field or top of the one before it.
                aggregate = payload.aggregate
                field = top_n = None
            if "field" in sent:
                field = payload.field
            if "top_n" in sent:
                top_n = payload.top_n
            try:
                check_shape(aggregate, field, top_n)
            except ValueError as error:
                raise errors.dashboard_card_shape(str(error)) from None
            _checked_field(await field_catalog(db, workspace_id, field), field)
            card.aggregate, card.field, card.top_n = aggregate.value, field, top_n
            if "query" in sent and payload.query is not None:
                await _check_query(db, workspace_id, payload.query)
                if payload.query != card.query:
                    # No longer the list card 0030 made: its downgrade leaves it be.
                    card.list_id = None
                card.query = payload.query
        await db.flush()
        (result,) = await card_outs(db, workspace_id, [card], today=today)
        await uow.commit()
        return result


async def save_group(
    card_id: UUID,
    payload: GroupContentIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardOut:
    """A group's title, click-through and tiles, all at once: the tiles sent,
    in their order, replace the ones it had; a tile that does not check
    leaves it as it was."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        card = await _owned_card(db, workspace, card_id)
        if card.kind != "group":
            raise errors.dashboard_card_shape("Only a group has tiles")
        await _check_tiles(db, workspace_id, payload.tiles)
        card.title, card.click_through = payload.title, payload.click_through
        card.icon = payload.icon
        await db.execute(delete(DashboardTile).where(DashboardTile.card_id == card.id))
        db.add_all(tile_rows(workspace_id, card.id, payload.tiles))
        await db.flush()
        (result,) = await card_outs(db, workspace_id, [card])
        await uow.commit()
        return result


async def delete_card(
    card_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    async with uow_factory() as uow:
        card = await _owned_card(db, workspace, card_id)
        await db.delete(card)
        await uow.commit()


async def duplicate_card(
    card_id: UUID,
    payload: DuplicateCardIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    today: date | None = None,
) -> DashboardCardOut:
    """A copy of the card with its tiles: right after it on its own
    dashboard, or at the end of another the member may change."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        if payload.dashboard_id is None:
            card = await _owned_card(db, workspace, card_id)
            into = card.dashboard_id
        else:
            # A copy onto a page the member may change, of a card on any page
            # they see: a viewer copies a shared card onto a page of their own.
            card = await _seen_card(db, workspace, card_id)
            into = (await editable_dashboard(db, workspace, payload.dashboard_id)).id
        if await _held(db, into) >= MAX_CARDS:
            raise errors.dashboard_card_limit(MAX_CARDS)
        if into == card.dashboard_id:
            position = card.position + 1
            await db.execute(
                update(DashboardCard)
                .where(DashboardCard.dashboard_id == into, DashboardCard.position >= position)
                .values(position=DashboardCard.position + 1)
                .execution_options(synchronize_session=False)
            )
        else:
            position = await _end(db, into)
        copy = DashboardCard(
            workspace_id=workspace_id,
            dashboard_id=into,
            kind=card.kind,
            list_id=None,
            query=card.query,
            aggregate=card.aggregate,
            field=card.field,
            top_n=card.top_n,
            title=card.title,
            icon=card.icon,
            chart_by=card.chart_by,
            chart_step=card.chart_step,
            chart_steps=card.chart_steps,
            column=card.column,
            span=card.span,
            click_through=card.click_through,
            position=position,
            hidden=False,
        )
        db.add(copy)
        await db.flush()
        for tile in (await card_tiles(db, [card])).get(card.id, []):
            db.add(
                DashboardTile(
                    workspace_id=workspace_id,
                    card_id=copy.id,
                    position=tile.position,
                    label=tile.label,
                    query=tile.query,
                    aggregate=tile.aggregate,
                    field=tile.field,
                    tone=tile.tone,
                    note=tile.note,
                    note_query=tile.note_query,
                )
            )
        await db.flush()
        (result,) = await card_outs(db, workspace_id, [copy], today=today)
        await uow.commit()
        return result


async def save_layout(
    dashboard_id: UUID,
    payload: DashboardLayoutIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    today: date | None = None,
) -> DashboardCardsOut:
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace.workspace_id)
        dashboard = await editable_dashboard(db, workspace, dashboard_id)
        by_key = {_key(row): row for row in await card_rows(db, dashboard.id)}
        if {card.key for card in payload.cards} != set(by_key):
            raise errors.dashboard_layout_stale()
        for position, sent in enumerate(payload.cards):
            row = by_key[sent.key]
            row.position = position
            row.column = sent.column.value
            row.span = sent.span.value
            row.hidden = sent.hidden
        await db.flush()
        result = await list_cards(dashboard.id, workspace, db, today=today)
        await uow.commit()
        return result
