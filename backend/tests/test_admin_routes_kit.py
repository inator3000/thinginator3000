"""Thinginator's /admin account routes stand in for four of backend-kit's: a
kit whose admin router no longer has one of them stops the app at start,
rather than leaving its own route next to Thinginator's."""

from __future__ import annotations

import pytest
from fastapi import APIRouter

from app.main import admin_config
from app.transport.http import admin


def test_a_kit_router_without_a_replaced_route_fails_at_start(monkeypatch) -> None:
    def kit_without_the_list(cfg) -> APIRouter:
        kit = APIRouter(prefix="/admin")

        @kit.post("/users/{user_id}/disable")
        async def disable(user_id: str) -> None: ...

        return kit

    monkeypatch.setattr(admin, "create_admin_router", kit_without_the_list)
    with pytest.raises(RuntimeError, match="/admin/users"):
        admin.create_router(admin_config)
