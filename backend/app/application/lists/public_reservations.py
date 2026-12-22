"""What a visitor holding a list's public link does with its reservations:
reserve some of a wanted Thing, take that back, and restore the page's key
on another browser from its recovery code (``reservations``).

A link that opens nothing, a ``ref`` the link does not name and a missing or
malformed key all answer the link's 404.
"""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.lists import reservations, shares
from app.contracts.lists import (
    PublicListOut,
    PublicReservationOut,
    ReservationMode,
    ReserveIn,
)
from app.contracts.things import ThingStatus
from app.ports.persistence import UnitOfWorkFactory
from db.models import ListItem, ListReservation, ListShare, Thing, ThingList


async def _opened(
    token: str, key: str | None, db: AsyncSession, secret: str
) -> tuple[ListShare, ThingList, str]:
    share, the_list = await shares._resolve(token, db, secret)
    if not reservations.valid_key(key):
        raise errors.list_share_not_found()
    # A dynamic list, or a static one that takes none: its rows are kept, untouched.
    if not reservations.takes_reservations(the_list):
        raise errors.reservation_not_reservable()
    return share, the_list, reservations.holder_hash(secret, the_list.id, key)


async def _item_of(
    db: AsyncSession, share: ListShare, the_list: ThingList, ref: str, secret: str
) -> ListItem:
    """The list's item ``ref`` names under this link, row-locked: visitors
    reserving the same item take turns; other items wait for none of them."""

    item_ids = (
        await db.execute(
            select(ListItem.id).where(
                ListItem.workspace_id == the_list.workspace_id, ListItem.list_id == the_list.id
            )
        )
    ).scalars()
    found = next(
        (
            item_id
            for item_id in item_ids
            if reservations.item_ref(secret, share.nonce, item_id) == ref
        ),
        None,
    )
    if found is None:
        raise errors.list_share_not_found()
    item = (
        await db.execute(select(ListItem).where(ListItem.id == found).with_for_update())
    ).scalar_one_or_none()
    if item is None:
        raise errors.list_share_not_found()
    return item


async def _state(
    db: AsyncSession, share: ListShare, the_list: ThingList, item: ListItem, holder: str, secret
) -> PublicReservationOut:
    state = (await reservations.public_states(db, the_list, share.nonce, secret, holder))[
        item.thing_id
    ]
    return PublicReservationOut(
        ref=state.ref,
        reservable=state.reservable,
        wanted=state.wanted,
        reserved=state.reserved,
        mine=state.mine or 0,
    )


async def reserve(
    token: str,
    ref: str,
    payload: ReserveIn,
    key: str | None,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    secret: str,
    max_per_visitor: int,
) -> PublicReservationOut:
    """The visitor's reservation of ``payload.count`` of the Thing (theirs
    replaced, not added to), if that many are left beside everyone else's or
    they hold that many already."""

    async with uow_factory() as uow:
        share, the_list, holder = await _opened(token, key, db, secret)
        item = await _item_of(db, share, the_list, ref, secret)
        thing = (
            await db.execute(
                select(Thing.status, Thing.quantity).where(
                    Thing.id == item.thing_id, Thing.workspace_id == item.workspace_id
                )
            )
        ).one()
        if thing.status != ThingStatus.WANTED:
            raise errors.reservation_not_reservable()
        mine = (
            await db.execute(
                select(ListReservation).where(
                    ListReservation.list_item_id == item.id, ListReservation.holder_hash == holder
                )
            )
        ).scalar_one_or_none()
        others = (
            await db.execute(
                select(func.coalesce(func.sum(ListReservation.count), 0)).where(
                    ListReservation.list_item_id == item.id,
                    ListReservation.holder_hash != holder,
                )
            )
        ).scalar_one()
        # The owner may have lowered the quantity below what is reserved: a
        # visitor may still take fewer than they hold, never more.
        held_now = mine.count if mine is not None else 0
        if payload.count > held_now and others + payload.count > thing.quantity:
            raise errors.reservation_full(max(thing.quantity - others, 0))
        if mine is None:
            # A soft cap: two keys' worth of Things at once may pass it by one.
            held = (
                await db.execute(
                    select(func.count())
                    .select_from(ListReservation)
                    .join(
                        ListItem,
                        (ListItem.id == ListReservation.list_item_id)
                        & (ListItem.workspace_id == ListReservation.workspace_id),
                    )
                    .where(ListItem.list_id == the_list.id, ListReservation.holder_hash == holder)
                )
            ).scalar_one()
            if held >= max_per_visitor:
                raise errors.reservation_limit(max_per_visitor)
            mine = ListReservation(
                workspace_id=item.workspace_id, list_item_id=item.id, holder_hash=holder
            )
            db.add(mine)
        mine.count = payload.count
        # A surprise keeps no name, whatever was sent: the owner may ask to see
        # who reserved what later, and must not learn it then.
        shown = the_list.reservations == ReservationMode.SHOWN
        mine.name = payload.name if shown else None
        await db.flush()
        result = await _state(db, share, the_list, item, holder, secret)
        await uow.commit()
        return result


async def unreserve(
    token: str,
    ref: str,
    key: str | None,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    secret: str,
) -> None:
    """The visitor's reservation of the Thing gone; another key's stays,
    and a key with none there is no error."""

    async with uow_factory() as uow:
        share, the_list, holder = await _opened(token, key, db, secret)
        item = await _item_of(db, share, the_list, ref, secret)
        await db.execute(
            delete(ListReservation)
            .where(ListReservation.list_item_id == item.id, ListReservation.holder_hash == holder)
            .execution_options(synchronize_session=False)
        )
        await uow.commit()


async def restore(
    token: str,
    key: str | None,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    secret: str,
    codes: reservations.CodeLimits,
    client: str,
) -> PublicListOut:
    """The list as the key's own page shows it, when the key holds a
    reservation here; otherwise "no reservations for this code", counted
    against this client's codes on the list and the list's backstop. Past
    either limit the client's restores on the list are refused for a
    minute, right or wrong."""

    async with uow_factory():
        share, the_list = await shares._resolve(token, db, secret)
        if not reservations.takes_reservations(the_list) or not reservations.valid_key(key):
            raise errors.reservation_code_unknown()
        wait = codes.restore_locked_for(the_list.id, client)
        if wait:
            raise errors.reservation_codes_locked(wait)
        holder = reservations.holder_hash(secret, the_list.id, key)
        if not await reservations.holds_any(db, the_list, holder):
            codes.fail(the_list.id, client, restoring=True)
            raise errors.reservation_code_unknown()
        # A read: nothing is written, the link's view stamp included.
        return await shares._public_out(token, db, share, the_list, secret, holder)
