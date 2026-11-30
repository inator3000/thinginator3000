"""A list's public link (``/l/<token>``): turning it on, replacing it and
turning it off, and what anyone holding it reads.

The token is ``base64url(HMAC-SHA256(secret, "list-share:v1:" + nonce))``
under the app's ``JWT_SECRET`` (passed in by the transport layer): 43
characters, 256 bits. The row holds the nonce and the token's sha256, the
lookup key; the server can rebuild the link to show it again, and a copy of
the database alone opens nothing. A new ``JWT_SECRET`` ends every link.

Whoever holds the link reads the list's name and description and, for each of its Things,
the name, status, cover thumbnail and the list item's own note, and from
its Purchase & warranty block (while the Thing shows it) the price and the
Link as a where-to-buy address (only an ``http(s)`` one, unless the
workspace hides the field): never a Thing's id, place,
tags, fields or notes, other photos or originals. A link that does not open a list (malformed, replaced, turned
off, its list deleted) is the same 404 every time.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

import anyio
from inator_backend_kit import close_clean_read_transaction
from inator_backend_kit.context import OperationContext
from inator_backend_kit.errors import InsufficientStorageError, InvalidInputError, NotFoundError
from sqlalchemy import Select, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors, thing_query
from app.application.classes import state as class_state
from app.application.files import media
from app.application.files import presenters as files
from app.application.files.presenters import PHOTO
from app.application.lists import reservations
from app.application.lists.commands import _owned, static_list_items
from app.application.thing_query.today import account_today
from app.application.things import presenters
from app.application.things.queries import filtered, joined, order_by, query_order, thing_order
from app.contracts.links import web_link
from app.contracts.lists import (
    ListKind,
    ListShareOut,
    PublicListOut,
    ReservationMode,
    ViewMode,
)
from app.contracts.things import SortDirection, ThingSort
from app.ports.files import FileStore, StoredObject, Variant
from app.ports.persistence import UnitOfWorkFactory
from db.models import ListItem, ListShare, Thing, ThingFile, ThingList, utc_now

# Owners and editors see and change a list's link; a viewer sees only that it has one.
WRITE_ROLES = frozenset({"owner", "editor"})
# The most Things a link shows (a dynamic list may find many more).
PUBLIC_MAX_THINGS = 500
# ``last_viewed_at`` is written at most this often: a busy link is no write load.
VIEW_STAMP_EVERY = timedelta(hours=1)
# A public cover is a thumbnail of a photo the list shows now: kept briefly, not forever.
PUBLIC_PHOTO_CACHE = "private, max-age=300"

_DOMAIN = b"list-share:v1:"
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def make_token(secret: str, nonce: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), _DOMAIN + nonce.encode("ascii"), hashlib.sha256)
    return base64.urlsafe_b64encode(digest.digest()).rstrip(b"=").decode("ascii")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _path(token: str) -> str:
    return f"/l/{token}"


def _share_out(share: ListShare, secret: str) -> ListShareOut:
    return ListShareOut(
        path=_path(make_token(secret, share.nonce)),
        created_at=share.created_at,
        last_viewed_at=share.last_viewed_at,
    )


def _require_writer(workspace: OperationContext) -> None:
    # Reading is open to every member of the workspace's routes; the link is not.
    if workspace.role not in WRITE_ROLES:
        raise errors.workspace_editor_required()


def _fresh(share: ListShare, secret: str, actor_id) -> None:
    share.nonce = secrets.token_urlsafe(32)
    share.token_hash = hash_token(make_token(secret, share.nonce))
    share.created_at = utc_now()
    share.created_by_id = actor_id if isinstance(actor_id, UUID) else None
    share.last_viewed_at = None


async def _share_of(db: AsyncSession, list_id: UUID, *, for_update: bool = False):
    statement = select(ListShare).where(ListShare.list_id == list_id)
    if for_update:
        statement = statement.with_for_update()
    return (await db.execute(statement)).scalar_one_or_none()


async def get_share(
    list_id: UUID, workspace: OperationContext, db: AsyncSession, secret: str
) -> ListShareOut:
    _require_writer(workspace)
    the_list = await _owned(db, workspace.workspace_id, list_id, for_update=False)
    share = await _share_of(db, the_list.id)
    if share is None:
        raise errors.list_not_shared()
    return _share_out(share, secret)


async def share_on(
    list_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    secret: str,
) -> ListShareOut:
    """The list's link: the one it has, or a new one."""

    _require_writer(workspace)
    async with uow_factory() as uow:
        # The list's row lock: two requests turning it on make one link.
        the_list = await _owned(db, workspace.workspace_id, list_id)
        share = await _share_of(db, the_list.id)
        if share is None:
            share = ListShare(list_id=the_list.id, workspace_id=the_list.workspace_id)
            _fresh(share, secret, workspace.actor_id)
            db.add(share)
            await db.flush()
        result = _share_out(share, secret)
        await uow.commit()
        return result


async def regenerate(
    list_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    secret: str,
) -> ListShareOut:
    """A new link in place of the old one, which stops working at once."""

    _require_writer(workspace)
    async with uow_factory() as uow:
        the_list = await _owned(db, workspace.workspace_id, list_id)
        share = await _share_of(db, the_list.id, for_update=True)
        if share is None:
            raise errors.list_not_shared()
        _fresh(share, secret, workspace.actor_id)
        await db.flush()
        result = _share_out(share, secret)
        await uow.commit()
        return result


async def share_off(
    list_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    """No link any more; turning off a list without one is no error."""

    _require_writer(workspace)
    async with uow_factory() as uow:
        the_list = await _owned(db, workspace.workspace_id, list_id)
        share = await _share_of(db, the_list.id, for_update=True)
        if share is not None:
            await db.delete(share)
        await uow.commit()


async def _resolve(token: str, db: AsyncSession, secret: str) -> tuple[ListShare, ThingList]:
    # Malformed is a miss before any query; every miss reads the same.
    if not _TOKEN.fullmatch(token):
        raise errors.list_share_not_found()
    found = (
        await db.execute(
            select(ListShare, ThingList)
            .join(
                ThingList,
                (ThingList.id == ListShare.list_id)
                & (ThingList.workspace_id == ListShare.workspace_id),
            )
            .where(ListShare.token_hash == hash_token(token))
        )
    ).one_or_none()
    if found is None or not hmac.compare_digest(make_token(secret, found[0].nonce), token):
        raise errors.list_share_not_found()
    return found[0], found[1]


async def _found(db: AsyncSession, share: ListShare, the_list: ThingList, statement: Select):
    """``statement`` narrowed to what the dynamic list's search and filters
    find now, and the search's own sort; ``None`` where the saved search no
    longer reads (a class renamed): it finds nothing. Its ``today`` and
    ``+60d`` count from the day of whoever shared it, as the list's own page
    does for them (UTC where no account shared it)."""

    try:
        query = (
            await thing_query.read(
                db,
                the_list.workspace_id,
                the_list.q,
                today=await account_today(db, share.created_by_id),
            )
            if the_list.q
            else None
        )
        statement = await filtered(
            statement,
            db,
            the_list.workspace_id,
            q=query,
            within=the_list.place_id,
            statuses=[the_list.status] if the_list.status else None,
            tag=the_list.tag,
        )
        return statement, query.sorts() if query else [], query.totals if query else None
    except thing_query.QueryError:
        return None


async def _dynamic_things(db: AsyncSession, share: ListShare, the_list: ThingList) -> list[Thing]:
    workspace_id = the_list.workspace_id
    found = await _found(db, share, the_list, select(Thing).options(selectinload(Thing.tags)))
    if found is None:
        return []
    statement, terms, totals = found
    if terms:
        order = query_order(terms, workspace_id, totals)
    else:
        order = await thing_order(
            db,
            workspace_id,
            ThingSort(the_list.sort),
            SortDirection(the_list.direction) if the_list.direction else None,
            the_list.sort_field,
        )
    rows = await db.execute(
        joined(statement, order).order_by(*order_by(order)).limit(PUBLIC_MAX_THINGS + 1)
    )
    return list(rows.scalars())


@dataclass(frozen=True)
class _Shown:
    summary: dict
    note: str | None


async def _shown(db: AsyncSession, share: ListShare, the_list: ThingList) -> list[_Shown]:
    if the_list.kind == ListKind.STATIC:
        items = await static_list_items(db, the_list.workspace_id, the_list, [])
        return [
            _Shown(item.thing.model_dump(), item.note)
            for item in items.items[: PUBLIC_MAX_THINGS + 1]
        ]
    things = await _dynamic_things(db, share, the_list)
    summaries = await presenters.summaries(db, the_list.workspace_id, things)
    return [_Shown(summary, None) for summary in summaries]


async def _public_out(
    token: str,
    db: AsyncSession,
    share: ListShare,
    the_list: ThingList,
    secret: str,
    holder: str | None = None,
) -> PublicListOut:
    hidden = await class_state.hidden_columns(db, the_list.workspace_id)
    shown = await _shown(db, share, the_list)
    reserving = reservations.takes_reservations(the_list)
    states = (
        await reservations.public_states(db, the_list, share.nonce, secret, holder)
        if reserving
        else {}
    )
    # A Thing that leaves its Purchase block out keeps its price and Link private too.
    purchase = (
        {
            thing_id: link
            for thing_id, link in (
                await db.execute(
                    select(Thing.id, Thing.link).where(
                        Thing.workspace_id == the_list.workspace_id,
                        Thing.id.in_([one.summary["id"] for one in shown]),
                        Thing.purchase_shown,
                    )
                )
            ).all()
        }
        if shown
        else {}
    )
    things = []
    for one in shown[:PUBLIC_MAX_THINGS]:
        summary = one.summary
        cover = summary.get("cover")
        # A workspace cannot hide the price (``builtin.PURCHASE``); the list's
        # Price column is how its own pages show it, not what the link reads.
        price = summary.get("price") if summary["id"] in purchase else None
        link = purchase.get(summary["id"]) if "link" not in hidden else None
        state = states.get(summary["id"])
        things.append(
            {
                "name": summary["name"],
                "status": summary["status"],
                "note": one.note,
                "price": (
                    {"amount": price, "currency": summary.get("currency")}
                    if price is not None
                    else None
                ),
                "photo_url": (f"/api/public/lists/{token}/photos/{cover['id']}" if cover else None),
                "photo_large_url": (
                    f"/api/public/lists/{token}/photos/{cover['id']}/large" if cover else None
                ),
                # Only a web address: a value saved before Links were checked may be anything.
                "link": web_link(link) if link else None,
                "ref": state.ref if state else None,
                "reservable": state.reservable if state else False,
                "wanted": state.wanted if state else None,
                "reserved": state.reserved if state else None,
                "mine": state.mine if state else None,
            }
        )
    return PublicListOut.model_validate(
        {
            "name": the_list.name,
            "description": the_list.description,
            "kind": the_list.kind,
            "view": ViewMode.CARDS if the_list.view == ViewMode.CARDS else ViewMode.ROWS,
            "things": things,
            "truncated": len(shown) > PUBLIC_MAX_THINGS,
            "reservations": the_list.reservations if reserving else ReservationMode.OFF,
            "visitor_scope": (
                reservations.visitor_scope(secret, the_list.id) if reserving else None
            ),
        }
    )


async def _holder_of(
    db: AsyncSession,
    the_list: ThingList,
    key: str | None,
    secret: str,
    codes: reservations.CodeLimits | None,
    client: str,
) -> str | None:
    """The visitor's ``holder_hash`` for ``mine``, or ``None``: no key, or
    one the page should not be told about. A key that holds nothing on the
    list counts as this client's code that matched nothing, so reading the
    list is no way round the codes' limit; while this client is past it, no
    key of theirs is read."""

    if key is None or not reservations.takes_reservations(the_list):
        return None
    if not reservations.valid_key(key):
        return None
    if codes is not None and codes.read_locked(the_list.id, client):
        return None
    holder = reservations.holder_hash(secret, the_list.id, key)
    if codes is not None and not await reservations.holds_any(db, the_list, holder):
        codes.fail(the_list.id, client, restoring=False)
    return holder


async def public_list(
    token: str,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    secret: str,
    visitor_key: str | None = None,
    codes: reservations.CodeLimits | None = None,
    client: str = "",
) -> PublicListOut:
    """What the link opens, built whole before the share's ``last_viewed_at``
    is stamped (at most once an hour); a read that stamps nothing commits nothing.
    With a visitor's key (``X-Visitor-Key``), each Thing says how many of it
    the key reserved."""

    async with uow_factory() as uow:
        share, the_list = await _resolve(token, db, secret)
        holder = await _holder_of(db, the_list, visitor_key, secret, codes, client)
        result = await _public_out(token, db, share, the_list, secret, holder)
        now = utc_now()
        if share.last_viewed_at is None or now - share.last_viewed_at >= VIEW_STAMP_EVERY:
            # A link turned off or replaced meanwhile matches no row: no stamp, no error.
            await db.execute(
                update(ListShare)
                .where(
                    ListShare.list_id == share.list_id,
                    ListShare.token_hash == share.token_hash,
                )
                .values(last_viewed_at=now)
                .execution_options(synchronize_session=False)
            )
            await uow.commit()
        return result


async def public_name(token: str, db: AsyncSession, secret: str) -> str | None:
    """The name of the list the link opens, or ``None`` for every miss alike:
    all a link's page tells a reader that does not run it (a link preview).
    Not an opening of the link: ``last_viewed_at`` stays as it is."""

    try:
        _share, the_list = await _resolve(token, db, secret)
        name = the_list.name
    except NotFoundError:
        name = None
    await close_clean_read_transaction(db)
    return name


async def _in_list(db: AsyncSession, share: ListShare, the_list: ThingList, thing_id: UUID) -> bool:
    workspace_id = the_list.workspace_id
    if the_list.kind == ListKind.STATIC:
        statement = select(
            exists().where(
                ListItem.workspace_id == workspace_id,
                ListItem.list_id == the_list.id,
                ListItem.thing_id == thing_id,
            )
        )
        return bool((await db.execute(statement)).scalar_one())
    found = await _found(db, share, the_list, select(Thing.id).where(Thing.id == thing_id))
    if found is None:
        return False
    return (await db.execute(found[0].limit(1))).scalar_one_or_none() is not None


async def public_photo(
    token: str,
    photo_id: UUID,
    db: AsyncSession,
    store: FileStore,
    secret: str,
    *,
    large: bool = False,
) -> StoredObject:
    """The cover of a Thing the list shows now, its thumbnail or (``large``)
    its preview; anything else is the link's 404. Never the original."""

    share, the_list = await _resolve(token, db, secret)
    workspace_id = the_list.workspace_id
    photo = (
        await db.execute(
            select(ThingFile).where(
                ThingFile.id == photo_id,
                ThingFile.workspace_id == workspace_id,
                ThingFile.role == PHOTO,
            )
        )
    ).scalar_one_or_none()
    if photo is None or not await _in_list(db, share, the_list, photo.thing_id):
        raise errors.list_share_not_found()
    cover = (await files.covers(db, workspace_id, [photo.thing_id])).get(photo.thing_id)
    if cover is None or cover["id"] != photo.id:
        raise errors.list_share_not_found()
    # The files are read with no transaction open (a preview is a decode).
    file_id = photo.id
    await close_clean_read_transaction(db)
    stored = None
    if large:
        stored = await _preview(db, store, workspace_id, file_id)
    if stored is None:
        stored = await anyio.to_thread.run_sync(
            store.open, workspace_id, file_id, Variant.THUMBNAIL
        )
    if stored is None:
        raise errors.list_share_not_found()
    return stored


async def _preview(
    db: AsyncSession, store: FileStore, workspace_id: UUID, photo_id: UUID
) -> StoredObject | None:
    """The photo's stored preview, made from its original the first time a
    link asks for it. ``None`` (the caller shows the thumbnail) when it cannot
    be made or kept: no original, a photo the decoder no longer takes, a full
    disk."""

    stored = await anyio.to_thread.run_sync(store.open, workspace_id, photo_id, Variant.PREVIEW)
    if stored is not None:
        return stored
    # A full disk shows the thumbnail before the original is read or decoded:
    # a decode holds the slot uploads and imports wait for.
    try:
        await anyio.to_thread.run_sync(store.check_free_space)
    except InsufficientStorageError, OSError:
        return None
    original = await anyio.to_thread.run_sync(store.read, workspace_id, photo_id, Variant.ORIGINAL)
    if original is None:
        return None
    try:
        preview = await media.decode_preview(original)
        await anyio.to_thread.run_sync(
            store.write, workspace_id, photo_id, {Variant.PREVIEW: preview}
        )
    except InvalidInputError, InsufficientStorageError, OSError:
        return None
    # The photo deleted meanwhile (its row gone): its preview goes with it. A
    # delete removes the files after its commit, so one that commits later
    # takes this preview too. A missing file is no sign of a delete: a live
    # photo short of its thumbnail keeps its original for a restore.
    gone = (
        await db.execute(
            select(ThingFile.id).where(
                ThingFile.id == photo_id, ThingFile.workspace_id == workspace_id
            )
        )
    ).scalar_one_or_none() is None
    await close_clean_read_transaction(db)
    if gone:
        await anyio.to_thread.run_sync(store.remove, workspace_id, photo_id)
        return None
    return await anyio.to_thread.run_sync(store.open, workspace_id, photo_id, Variant.PREVIEW)
