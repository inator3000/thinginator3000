"""A list's public link, read without an account: ``/api/public/lists/{token}``
and its covers, behind a per-client rate limit.

What the link reads is never kept (``no-store``; a cover, briefly), never
indexed (``X-Robots-Tag``) and never sent on as a referrer, nor is the page
that shows it (``/l/<token>``, the SPA's HTML): ``PublicListHeaders`` sets
these on every answer under both prefixes, a 404 or a 429 included.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from inator_backend_kit import SlidingWindowRateLimiter
from inator_backend_kit.file_responses import FileCache, stored_file_response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import config
from app.application import errors
from app.application.files import media
from app.application.lists import shares
from app.contracts.lists import PublicListOut
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileStore
from app.transport.dependencies import SECURITY, get_db, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["public lists"])

# The list read, where a token would be guessed: strict.
public_list_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_PUBLIC_LIST_RATE_PER_MINUTE,
    detail="Too many requests; try again in a minute",
)
# Its covers apart: one page of a long list loads up to ``PUBLIC_MAX_THINGS`` of
# them at once, and a 429 there is a broken image that never comes back.
public_list_photo_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_PUBLIC_LIST_PHOTO_RATE_PER_MINUTE,
    detail="Too many requests; try again in a minute",
)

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
async def public_list(token: str, db: AsyncSession = Depends(get_db)):
    """The list a public link opens: its name and, for each of its Things,
    the name, status, cover and the list's note, its price and where-to-buy
    Link. A link that opens nothing is the same 404 every time."""

    return await shares.public_list(token, db, mutation_uow_factory(db), SECURITY.secret)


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
