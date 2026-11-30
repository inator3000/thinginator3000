"""Each request reads ``today`` for its own account only
(``thing_query.today.request_scope``): an account noted by one request is
never the day of the next, a public link's included."""

from __future__ import annotations

from starlette.types import ASGIApp, Receive, Scope, Send

from app.application.thing_query.today import request_scope


class SearchDayScope:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        with request_scope():
            await self.app(scope, receive, send)
