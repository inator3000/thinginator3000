"""Reservations on a static list's public link: a visitor reserves some of a
wanted Thing's quantity, so others see it is taken; the list's members see
who (``shown``) or only how many (``surprise``), and remove them.

Visitors have no account. The page makes a key, its recovery code (ten
Crockford base32 characters, 50 bits), for each list it reserves on, and
sends it as ``X-Visitor-Key``. The row holds only
``holder_hash = HMAC-SHA256(JWT_SECRET, "reservation:v1:" + list_id + ":" + key)``:
bound to the list, so the database cannot link one visitor across lists,
and under the app's secret, so a copy of the database cannot work a short
code back out. A new link keeps every key working (the hash names the list,
not its token); a new ``JWT_SECRET`` leaves the reservations to their list's
members.

A Thing's ``ref`` on the link is ``HMAC(JWT_SECRET, nonce + item id)``: it
changes with a new link and names no id.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from collections import OrderedDict, deque
from collections.abc import Hashable
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import monotonic
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.lists.commands import _owned
from app.contracts.lists import (
    VISITOR_KEY,
    ListKind,
    ListReservationOut,
    ListReservationsOut,
    ReservationMode,
)
from app.contracts.things import ThingStatus
from app.ports.persistence import UnitOfWorkFactory
from db.models import ListItem, ListReservation, Thing, ThingList

_HOLDER = b"reservation:v1:"
_REF = b"reservation-ref:v1:"
_SCOPE = b"reservation-scope:v1:"
REF_LENGTH = 22


def _mac(secret: str, message: bytes) -> bytes:
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).digest()


def _b64(digest: bytes) -> str:
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def valid_key(key: str | None) -> bool:
    return key is not None and VISITOR_KEY.fullmatch(key) is not None


def holder_hash(secret: str, list_id: UUID, key: str) -> str:
    return _mac(secret, _HOLDER + str(list_id).encode("ascii") + b":" + key.encode("ascii")).hex()


def item_ref(secret: str, nonce: str, item_id: UUID) -> str:
    message = _REF + nonce.encode("ascii") + b":" + str(item_id).encode("ascii")
    return _b64(_mac(secret, message))[:REF_LENGTH]


def visitor_scope(secret: str, list_id: UUID) -> str:
    return _b64(_mac(secret, _SCOPE + str(list_id).encode("ascii")))[:REF_LENGTH]


def takes_reservations(the_list: ThingList) -> bool:
    return the_list.kind == ListKind.STATIC and the_list.reservations != ReservationMode.OFF


class FailedCodes:
    """Codes that matched nothing over the last minute, per key (a list, or
    a list and a client): past ``limit`` the key takes no code until its
    oldest failure is a minute old. Kept in this process only, for at most
    ``max_keys`` keys; never a code."""

    def __init__(
        self, *, limit: int, window_seconds: float = 60.0, max_keys: int = 4096, clock=monotonic
    ) -> None:
        if limit < 1:
            raise ValueError("failed-code limit must be positive")
        self.limit = limit
        self._window = window_seconds
        self._max_keys = max_keys
        self._clock = clock
        self._failures: OrderedDict[Hashable, deque[float]] = OrderedDict()
        self._lock = Lock()

    def _bucket(self, key: Hashable, now: float) -> deque[float] | None:
        bucket = self._failures.get(key)
        if bucket is None:
            return None
        while bucket and bucket[0] <= now - self._window:
            bucket.popleft()
        if not bucket:
            del self._failures[key]
            return None
        return bucket

    def locked_for(self, key: Hashable) -> int:
        """Seconds until the key takes codes again; 0 while it does."""

        now = self._clock()
        with self._lock:
            bucket = self._bucket(key, now)
            if bucket is None or len(bucket) < self.limit:
                return 0
            return max(1, ceil(bucket[0] + self._window - now))

    def fail(self, key: Hashable) -> None:
        now = self._clock()
        with self._lock:
            bucket = self._bucket(key, now)
            if bucket is None:
                if len(self._failures) >= self._max_keys:
                    self._failures.popitem(last=False)
                bucket = deque()
                self._failures[key] = bucket
            bucket.append(now)
            self._failures.move_to_end(key)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()


class CodeLimits:
    """How many codes that match nothing a list takes. Each client has its
    own count per list (``per_client``): reading the list with a key that
    holds nothing there counts, as a restore does, and locks that client's
    codes on that list only, so no one can blind the other visitors. Codes
    restored, from all clients together, also count toward a list-wide
    backstop (``per_list``, much higher), which only locks restores. The
    client is the limiter's address, kept in this process only, as the
    rate limiters keep it."""

    def __init__(self, *, per_client: int, per_list: int, clock=monotonic) -> None:
        self.per_client = FailedCodes(limit=per_client, clock=clock)
        self.per_list = FailedCodes(limit=per_list, clock=clock)

    def read_locked(self, list_id: UUID, client: str) -> bool:
        return self.per_client.locked_for((list_id, client)) > 0

    def restore_locked_for(self, list_id: UUID, client: str) -> int:
        return max(self.per_client.locked_for((list_id, client)), self.per_list.locked_for(list_id))

    def fail(self, list_id: UUID, client: str, *, restoring: bool) -> None:
        self.per_client.fail((list_id, client))
        if restoring:
            self.per_list.fail(list_id)


@dataclass(frozen=True)
class ItemState:
    item_id: UUID
    ref: str
    reservable: bool
    wanted: int
    reserved: int
    mine: int | None


async def _totals(db: AsyncSession, item_ids: list[UUID]) -> dict[UUID, int]:
    if not item_ids:
        return {}
    rows = await db.execute(
        select(ListReservation.list_item_id, func.sum(ListReservation.count))
        .where(ListReservation.list_item_id.in_(item_ids))
        .group_by(ListReservation.list_item_id)
    )
    return {item_id: int(total) for item_id, total in rows.all()}


async def _mine(db: AsyncSession, item_ids: list[UUID], holder: str) -> dict[UUID, int]:
    if not item_ids:
        return {}
    rows = await db.execute(
        select(ListReservation.list_item_id, ListReservation.count).where(
            ListReservation.list_item_id.in_(item_ids), ListReservation.holder_hash == holder
        )
    )
    return dict(rows.all())


async def public_states(
    db: AsyncSession,
    the_list: ThingList,
    nonce: str,
    secret: str,
    holder: str | None,
) -> dict[UUID, ItemState]:
    """Each of the list's Things (by Thing id) as the link shows its
    reservations; ``mine`` only for a ``holder``."""

    rows = (
        await db.execute(
            select(ListItem.id, ListItem.thing_id, Thing.status, Thing.quantity)
            .join(
                Thing,
                (Thing.id == ListItem.thing_id) & (Thing.workspace_id == ListItem.workspace_id),
            )
            .where(ListItem.workspace_id == the_list.workspace_id, ListItem.list_id == the_list.id)
        )
    ).all()
    item_ids = [row[0] for row in rows]
    totals = await _totals(db, item_ids)
    mine = await _mine(db, item_ids, holder) if holder is not None else None
    return {
        thing_id: ItemState(
            item_id=item_id,
            ref=item_ref(secret, nonce, item_id),
            reservable=status == ThingStatus.WANTED,
            wanted=quantity,
            # An owner who lowers the quantity deletes nothing: it reads as all reserved.
            reserved=min(totals.get(item_id, 0), quantity),
            mine=None if mine is None else mine.get(item_id, 0),
        )
        for item_id, thing_id, status, quantity in rows
    }


async def holds_any(db: AsyncSession, the_list: ThingList, holder: str) -> bool:
    found = await db.execute(
        select(ListReservation.id)
        .join(
            ListItem,
            (ListItem.id == ListReservation.list_item_id)
            & (ListItem.workspace_id == ListReservation.workspace_id),
        )
        .where(ListItem.list_id == the_list.id, ListReservation.holder_hash == holder)
        .limit(1)
    )
    return found.scalar_one_or_none() is not None


async def list_reservations(
    list_id: UUID, workspace: OperationContext, db: AsyncSession
) -> ListReservationsOut:
    """Every reservation of the list in ``shown`` mode; only their total in
    ``surprise`` mode (for every member, its owners too) or while it takes none."""

    the_list = await _owned(db, workspace.workspace_id, list_id, for_update=False)
    rows = (
        await db.execute(
            select(ListReservation, ListItem.thing_id)
            .join(
                ListItem,
                (ListItem.id == ListReservation.list_item_id)
                & (ListItem.workspace_id == ListReservation.workspace_id),
            )
            .where(ListItem.workspace_id == the_list.workspace_id, ListItem.list_id == the_list.id)
            .order_by(ListReservation.created_at, ListReservation.id)
        )
    ).all()
    shown = the_list.reservations == ReservationMode.SHOWN
    return ListReservationsOut(
        reservations=ReservationMode(the_list.reservations),
        total=sum(row.count for row, _thing_id in rows),
        items=(
            [
                ListReservationOut(
                    id=row.id,
                    thing_id=thing_id,
                    name=row.name,
                    count=row.count,
                    created_at=row.created_at,
                )
                for row, thing_id in rows
            ]
            if shown
            else None
        ),
    )


def _of_list(the_list: ThingList):
    return select(ListItem.id).where(
        ListItem.workspace_id == the_list.workspace_id, ListItem.list_id == the_list.id
    )


async def remove_reservation(
    list_id: UUID,
    reservation_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    async with uow_factory() as uow:
        the_list = await _owned(db, workspace.workspace_id, list_id)
        result = await db.execute(
            delete(ListReservation)
            .where(
                ListReservation.id == reservation_id,
                ListReservation.workspace_id == the_list.workspace_id,
                ListReservation.list_item_id.in_(_of_list(the_list)),
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 0:
            raise errors.reservation_not_found()
        await uow.commit()


async def clear_reservations(
    list_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    """Every reservation of the list gone; a list without any is no error."""

    async with uow_factory() as uow:
        the_list = await _owned(db, workspace.workspace_id, list_id)
        await db.execute(
            delete(ListReservation)
            .where(
                ListReservation.workspace_id == the_list.workspace_id,
                ListReservation.list_item_id.in_(_of_list(the_list)),
            )
            .execution_options(synchronize_session=False)
        )
        await uow.commit()
