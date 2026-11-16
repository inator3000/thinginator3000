"""A workspace's dashboard layout: its built-in cards and cards from lists,
in one order, each shown or hidden, shared by its members.

A workspace that never saved a layout has no rows and sees every built-in
card in ``DASHBOARD_BUILTINS`` order. The built-in rows are written when a
layout is first saved or a list card is first added (so the new card comes
after them); a built-in card added later (with a migration widening
``ck_dashboard_cards_builtin_key``) joins at the end. Changes
to the layout take the workspace's row lock, one at a time.
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors, thing_query
from app.application.dashboard import aggregates
from app.application.settings.commands import default_currency
from app.contracts.dashboard import (
    CardAggregate,
    DashboardCardIn,
    DashboardCardOut,
    DashboardCardPatch,
    DashboardCardPreviewOut,
    DashboardCardsOut,
    DashboardLayoutIn,
    check_shape,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import DASHBOARD_BUILTINS, DashboardCard, ThingList, Workspace

# The cards from lists a dashboard holds at most.
MAX_LIST_CARDS = 12
WRITE_ROLES = frozenset({"owner", "editor"})


def _key(card: DashboardCard) -> str:
    return card.builtin_key if card.kind == "builtin" else str(card.id)


async def _rows(db: AsyncSession, workspace_id: UUID) -> list[DashboardCard]:
    return list(
        (
            await db.execute(
                select(DashboardCard)
                .where(DashboardCard.workspace_id == workspace_id)
                .order_by(DashboardCard.position, DashboardCard.id)
            )
        )
        .scalars()
        .all()
    )


def _layout(rows: list[DashboardCard]) -> list[DashboardCard | str]:
    """The dashboard's cards in order: its rows, then each built-in card it
    has no row of (by its key), in the built-in order."""

    held = {row.builtin_key for row in rows if row.kind == "builtin"}
    return [*rows, *(key for key in DASHBOARD_BUILTINS if key not in held)]


async def _lock(db: AsyncSession, workspace_id: UUID) -> None:
    await db.execute(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())


async def _materialize(db: AsyncSession, workspace_id: UUID) -> list[DashboardCard]:
    """Every card of the layout as a row, at positions 0, 1, 2… in its order."""

    rows: list[DashboardCard] = []
    for position, item in enumerate(_layout(await _rows(db, workspace_id))):
        if isinstance(item, str):
            item = DashboardCard(workspace_id=workspace_id, kind="builtin", builtin_key=item)
            db.add(item)
        item.position = position
        rows.append(item)
    await db.flush()
    return rows


async def _list(db: AsyncSession, workspace_id: UUID, list_id: UUID) -> ThingList:
    found = (
        await db.execute(
            select(ThingList).where(ThingList.workspace_id == workspace_id, ThingList.id == list_id)
        )
    ).scalar_one_or_none()
    if found is None:
        raise errors.list_not_found()
    return found


async def _catalog(db: AsyncSession, workspace_id: UUID, *paths: str | None):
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


async def _card_out(
    db: AsyncSession,
    workspace_id: UUID,
    card: DashboardCard,
    lists: dict[UUID, ThingList],
    catalog: thing_query.Catalog,
    currency: str,
) -> DashboardCardOut:
    if card.kind == "builtin":
        return DashboardCardOut(
            key=card.builtin_key, kind="builtin", builtin_key=card.builtin_key, hidden=card.hidden
        )
    the_list = lists[card.list_id]
    field = aggregates.find_field(catalog, card.field) if card.field else None
    aggregate = CardAggregate(card.aggregate)
    result = await aggregates.card_result(
        db, workspace_id, the_list, aggregate, field, card.top_n, default_currency=currency
    )
    return DashboardCardOut(
        key=str(card.id),
        kind="list",
        id=card.id,
        list={"id": the_list.id, "name": the_list.name, "kind": the_list.kind},
        aggregate=aggregate,
        field=card.field,
        field_label=field.label if field else None,
        unit=field.unit if field else None,
        top_n=card.top_n,
        title=card.title or the_list.name,
        hidden=card.hidden,
        result=result,
    )


async def _outs(
    db: AsyncSession, workspace_id: UUID, cards: list[DashboardCard]
) -> list[DashboardCardOut]:
    list_ids = {card.list_id for card in cards if card.list_id is not None}
    lists = {
        found.id: found
        for found in (
            await db.execute(
                select(ThingList).where(
                    ThingList.workspace_id == workspace_id, ThingList.id.in_(list_ids)
                )
            )
        ).scalars()
    }
    catalog = await _catalog(db, workspace_id, *(card.field for card in cards))
    currency = await default_currency(db, workspace_id)
    return [await _card_out(db, workspace_id, card, lists, catalog, currency) for card in cards]


async def list_cards(workspace: OperationContext, db: AsyncSession) -> DashboardCardsOut:
    workspace_id = workspace.workspace_id
    layout = _layout(await _rows(db, workspace_id))
    rows = [
        item
        if isinstance(item, DashboardCard)
        else DashboardCard(kind="builtin", builtin_key=item, hidden=False)
        for item in layout
    ]
    return DashboardCardsOut(
        cards=await _outs(db, workspace_id, rows), can_edit=workspace.role in WRITE_ROLES
    )


async def preview_card(
    payload: DashboardCardIn, workspace: OperationContext, db: AsyncSession
) -> DashboardCardPreviewOut:
    workspace_id = workspace.workspace_id
    the_list = await _list(db, workspace_id, payload.list_id)
    field = _checked_field(await _catalog(db, workspace_id, payload.field), payload.field)
    result = await aggregates.card_result(
        db,
        workspace_id,
        the_list,
        payload.aggregate,
        field,
        payload.top_n,
        default_currency=await default_currency(db, workspace_id),
    )
    return DashboardCardPreviewOut(
        field_label=field.label if field else None,
        unit=field.unit if field else None,
        title=payload.title or the_list.name,
        result=result,
    )


async def create_card(
    payload: DashboardCardIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await _lock(db, workspace_id)
        await _list(db, workspace_id, payload.list_id)
        _checked_field(await _catalog(db, workspace_id, payload.field), payload.field)
        held = (
            await db.execute(
                select(func.count()).where(
                    DashboardCard.workspace_id == workspace_id, DashboardCard.kind == "list"
                )
            )
        ).scalar_one()
        if held >= MAX_LIST_CARDS:
            raise errors.dashboard_card_limit(MAX_LIST_CARDS)
        rows = await _materialize(db, workspace_id)
        card = DashboardCard(
            workspace_id=workspace_id,
            kind="list",
            list_id=payload.list_id,
            aggregate=payload.aggregate.value,
            field=payload.field,
            top_n=payload.top_n,
            title=payload.title,
            position=len(rows),
            hidden=False,
        )
        db.add(card)
        await db.flush()
        (result,) = await _outs(db, workspace_id, [card])
        await uow.commit()
        return result


async def _owned_card(db: AsyncSession, workspace_id: UUID, card_id: UUID) -> DashboardCard:
    card = (
        await db.execute(
            select(DashboardCard)
            .where(DashboardCard.workspace_id == workspace_id, DashboardCard.id == card_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if card is None:
        raise errors.dashboard_card_not_found()
    if card.kind == "builtin":
        raise errors.dashboard_builtin_card()
    return card


async def update_card(
    card_id: UUID,
    payload: DashboardCardPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        card = await _owned_card(db, workspace_id, card_id)
        sent = payload.model_fields_set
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
        _checked_field(await _catalog(db, workspace_id, field), field)
        card.aggregate, card.field, card.top_n = aggregate.value, field, top_n
        if "title" in sent:
            card.title = payload.title
        await db.flush()
        (result,) = await _outs(db, workspace_id, [card])
        await uow.commit()
        return result


async def delete_card(
    card_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    async with uow_factory() as uow:
        await _lock(db, workspace.workspace_id)
        card = await _owned_card(db, workspace.workspace_id, card_id)
        await db.delete(card)
        await uow.commit()


async def save_layout(
    payload: DashboardLayoutIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardCardsOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await _lock(db, workspace_id)
        rows = await _materialize(db, workspace_id)
        by_key = {_key(row): row for row in rows}
        if set(payload.order) != set(by_key) or len(payload.order) != len(by_key):
            raise errors.dashboard_layout_stale()
        hidden = set(payload.hidden)
        for position, key in enumerate(payload.order):
            by_key[key].position = position
            by_key[key].hidden = key in hidden
        await db.flush()
        result = await list_cards(workspace, db)
        await uow.commit()
        return result
