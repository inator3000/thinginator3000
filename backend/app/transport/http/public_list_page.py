"""A list's public link page (``/l/<token>``): the SPA's ``index.html``, with
the list's name in ``<title>`` and ``og:title`` when the link opens a list.

A link preview (Telegram, Slack) reads the HTML and runs nothing, so without
this every link was the app's name. Only the name goes in: the description can
be a delivery address, and the Things, the owner and the workspace stay on the
page the script renders. Every other link (malformed, replaced, turned off, its
list deleted) and a client over its budget get ``index.html`` as it is, the
page every link gets, so the page says nothing of whether a link ever existed.

Registered after the kit's SPA fallback, which leaves the path to it; the
public link's headers (``PublicListHeaders``) apply as before.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from inator_backend_kit import SlidingWindowRateLimiter
from sqlalchemy.ext.asyncio import AsyncSession

from app import config
from app.application.lists import shares
from app.transport.dependencies import SECURITY, get_db
from app.transport.http.clients import client_key

router = APIRouter()

# Its own budget, as strict as the list read's: the page and the read it makes
# are two requests of one visit.
public_page_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_PUBLIC_LIST_RATE_PER_MINUTE,
    key_resolver=client_key,
    detail="Too many requests; try again in a minute",
)

_TITLE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def _named(index: str, name: str) -> str:
    """``index`` with ``<name> - <app>`` as its title (the tab's title once
    the page has loaded) and the name alone as ``og:title``."""

    found = _TITLE.search(index)
    if found is None:
        return index
    text = html.escape(name, quote=True)
    named = f'<title>{text} - {found.group(1)}</title><meta property="og:title" content="{text}">'
    return index[: found.start()] + named + index[found.end() :]


@router.api_route("/l/{token}", methods=["GET", "HEAD"], include_in_schema=False)
async def public_list_page(
    request: Request, token: str, db: AsyncSession = Depends(get_db)
) -> Response:
    index_path = Path(config.STATIC_DIR) / "index.html"
    if not index_path.is_file():
        # No built frontend (development, tests): nothing to serve, as before.
        raise HTTPException(status_code=404, detail="Not Found")
    index = await anyio.Path(index_path).read_text(encoding="utf-8")
    name = None
    try:
        public_page_rate_limit.check(request)
    except HTTPException:
        pass
    else:
        name = await shares.public_name(token, db, SECURITY.secret)
    return Response(_named(index, name) if name else index, media_type="text/html")
