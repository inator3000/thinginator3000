"""A list's public link, read without an account: ``/api/public/lists/{token}``
and its covers, behind a per-client rate limit.

What the link reads is never kept (``no-store``; a cover, briefly), never
indexed (``X-Robots-Tag``) and never sent on as a referrer, nor is the page
that shows it (``/l/<token>``, the SPA's HTML): ``PublicListHeaders`` sets
these on every answer under both prefixes, a 404 or a 429 included.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from inator_backend_kit import SlidingWindowRateLimiter
from inator_backend_kit.file_responses import FileCache, stored_file_response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import config
from app.application import errors
from app.application.files import media
from app.application.lists import public_reservations, reservations, shares
from app.contracts.lists import PublicListOut, PublicReservationOut, ReserveIn
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileStore
from app.transport.dependencies import SECURITY, get_db, mutation_uow_factory
from app.transport.http.clients import client_key
from app.transport.http_errors import error_responses

router = APIRouter(tags=["public lists"])

# The list read, where a token would be guessed: strict.
public_list_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_PUBLIC_LIST_RATE_PER_MINUTE,
    key_resolver=client_key,
    detail="Too many requests; try again in a minute",
)
# Its covers apart: one page of a long list loads up to ``PUBLIC_MAX_THINGS`` of
# them at once, and a 429 there is a broken image that never comes back.
public_list_photo_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE,
    key_resolver=client_key,
    detail="Too many requests; try again in a minute",
)

# Reserving, un-reserving and restoring by code, one limit for all three: a
# write anyone holding the link can send, and a code that could be guessed.
public_reserve_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_PUBLIC_RESERVE_RATE_PER_MINUTE,
    key_resolver=client_key,
    detail="Too many requests; try again in a minute",
)
# Codes that match nothing, per client and list, and a list-wide backstop
# for restores (``reservations.CodeLimits``).
code_limits = reservations.CodeLimits(
    per_client=config.THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE,
    per_list=config.THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE,
)

# The page's key for this list: header only, never a cookie, so a request
# from another site would need a CORS preflight the app does not allow.
VisitorKey = Header(default=None, alias="X-Visitor-Key", max_length=64)

API_PREFIX = "/api/public/lists/"
PAGE_PREFIX = "/l/"


class PublicListHeaders:
    """The public link's headers on everything under its two prefixes."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "") if scope["type"] == "http" else ""
        page = path.startswith(PAGE_PREFIX)
        if not (page or path.startswith(API_PREFIX)):
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Robots-Tag"] = "noindex, nofollow"
                headers["Referrer-Policy"] = "no-referrer"
                # A cover keeps its own brief cache; the page and everything else none.
                if page or "cache-control" not in headers:
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_with_headers)


@router.get(
    "/public/lists/{token}",
    response_model=PublicListOut,
    responses=error_responses(errors.LIST_SHARE_NOT_FOUND),
    dependencies=[Depends(public_list_rate_limit)],
    # Read without an account: the token is the only credential.
    openapi_extra={"security": []},
)
async def public_list(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
    x_visitor_key: str | None = VisitorKey,
):
    """The list a public link opens: its name and, for each of its Things,
    the name, status, cover and the list's note, its price and where-to-buy
    Link, and, on a list that takes reservations, how many are wanted and
    reserved (and, with ``X-Visitor-Key``, how many by this visitor). A link
    that opens nothing is the same 404 every time."""

    return await shares.public_list(
        token,
        db,
        mutation_uow_factory(db),
        SECURITY.secret,
        x_visitor_key,
        code_limits,
        client_key(request),
    )


_RESERVE_ERRORS = (
    errors.LIST_SHARE_NOT_FOUND,
    errors.RESERVATION_NOT_RESERVABLE,
)


@router.put(
    "/public/lists/{token}/reservations/{ref}",
    response_model=PublicReservationOut,
    responses=error_responses(*_RESERVE_ERRORS, errors.RESERVATION_FULL, errors.RESERVATION_LIMIT),
    dependencies=[Depends(public_reserve_rate_limit)],
    openapi_extra={"security": []},
)
async def reserve(
    token: str,
    ref: str,
    payload: ReserveIn,
    db: AsyncSession = Depends(get_db),
    x_visitor_key: str | None = VisitorKey,
):
    """Reserves ``count`` of a wanted Thing for the visitor's key, in place
    of what the key reserved of it before, if that many are left. Its name,
    if any, only the list's members see, and only in ``shown`` mode."""

    return await public_reservations.reserve(
        token,
        ref,
        payload,
        x_visitor_key,
        db,
        mutation_uow_factory(db),
        SECURITY.secret,
        config.THING_PUBLIC_RESERVE_MAX_PER_VISITOR,
    )


@router.delete(
    "/public/lists/{token}/reservations/{ref}",
    status_code=204,
    response_class=Response,
    responses=error_responses(*_RESERVE_ERRORS),
    dependencies=[Depends(public_reserve_rate_limit)],
    openapi_extra={"security": []},
)
async def unreserve(
    token: str,
    ref: str,
    db: AsyncSession = Depends(get_db),
    x_visitor_key: str | None = VisitorKey,
):
    """Takes back the key's reservation of the Thing; a key with none there
    is no error, and nobody else's is touched."""

    await public_reservations.unreserve(
        token, ref, x_visitor_key, db, mutation_uow_factory(db), SECURITY.secret
    )
    return Response(status_code=204)


@router.post(
    "/public/lists/{token}/restore",
    response_model=PublicListOut,
    responses=error_responses(
        errors.LIST_SHARE_NOT_FOUND,
        errors.RESERVATION_CODE_UNKNOWN,
        errors.RESERVATION_CODES_LOCKED,
    ),
    dependencies=[Depends(public_reserve_rate_limit)],
    openapi_extra={"security": []},
)
async def restore(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
    x_visitor_key: str | None = VisitorKey,
):
    """The list as the recovery code's own browser sees it, for a code that
    holds a reservation here; otherwise "no reservations for this code"
    and nothing more. Codes that match nothing count per client and list:
    past ``THING_PUBLIC_RESERVE_FAILED_CODES_PER_MINUTE`` that client's
    restores on the list are refused for a minute, and past
    ``THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE`` restores from
    all clients together are."""

    return await public_reservations.restore(
        token,
        x_visitor_key,
        db,
        mutation_uow_factory(db),
        SECURITY.secret,
        code_limits,
        client_key(request),
    )


@router.get(
    "/public/lists/{token}/photos/{photo_id}",
    response_class=Response,
    responses={
        200: {
            "description": "The cover's thumbnail",
            "content": {"image/webp": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses(errors.LIST_SHARE_NOT_FOUND),
    },
    dependencies=[Depends(public_list_photo_rate_limit)],
    openapi_extra={"security": []},
)
async def public_list_photo(
    request: Request,
    token: str,
    photo_id: UUID,
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """The cover thumbnail of a Thing the list shows now; never an original."""

    stored = await shares.public_photo(token, photo_id, db, store, SECURITY.secret)
    response = stored_file_response(
        stored,
        request=request,
        media_type=media.THUMBNAIL_TYPE,
        file_name="cover.webp",
        cache=FileCache.NO_STORE,
    )
    response.headers["Cache-Control"] = shares.PUBLIC_PHOTO_CACHE
    return response


@router.get(
    "/public/lists/{token}/photos/{photo_id}/large",
    response_class=Response,
    responses={
        200: {
            "description": "The cover at the size the page's dialog shows",
            "content": {"image/webp": {"schema": {"type": "string", "format": "binary"}}},
        },
        **error_responses(errors.LIST_SHARE_NOT_FOUND),
    },
    dependencies=[Depends(public_list_photo_rate_limit)],
    openapi_extra={"security": []},
)
async def public_list_photo_large(
    request: Request,
    token: str,
    photo_id: UUID,
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """The cover of a Thing the list shows now at up to 1280px, upright and
    without metadata (its thumbnail while that cannot be made); never an
    original. Counts with the thumbnails toward the photos' rate."""

    stored = await shares.public_photo(token, photo_id, db, store, SECURITY.secret, large=True)
    response = stored_file_response(
        stored,
        request=request,
        media_type=media.THUMBNAIL_TYPE,
        file_name="cover.webp",
        cache=FileCache.NO_STORE,
    )
    response.headers["Cache-Control"] = shares.PUBLIC_PHOTO_CACHE
    return response
