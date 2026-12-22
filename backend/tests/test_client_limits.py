"""Per-client limits count an IPv6 /64, which one subscriber has whole, as one client."""

from __future__ import annotations

import importlib
from secrets import randbelow

import pytest

from tests.app_http import app_request, app_request_raw
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _two_networks() -> tuple[str, str]:
    """Two /64 networks no other test has asked from (the limits outlive a test)."""

    site = f"2001:db8:{randbelow(0xFFFF):x}"
    return f"{site}:1::", f"{site}:2::"


async def _statuses(hosts: list[str], method: str, path: str, payload: dict | None = None):
    return [
        (await app_request(method, path, payload=payload, client_host=host))[0] for host in hosts
    ]


TOKEN = "A" * 43
SOME_ID = "019f0000-0000-7000-8000-000000000001"


@pytest.mark.parametrize(
    ("module", "limiter", "method", "path", "answer"),
    [
        ("public_lists", "public_list_rate_limit", "GET", f"/api/public/lists/{TOKEN}", 404),
        (
            "public_lists",
            "public_list_photo_rate_limit",
            "GET",
            f"/api/public/lists/{TOKEN}/photos/{SOME_ID}",
            404,
        ),
        (
            "public_lists",
            "public_reserve_rate_limit",
            "DELETE",
            f"/api/public/lists/{TOKEN}/reservations/{SOME_ID}",
            None,
        ),
        ("exports", "export_rate_limit", "GET", "/api/export", 200),
        ("exports", "csv_export_rate_limit", "GET", "/api/things.csv", 200),
    ],
)
async def test_addresses_of_one_network_share_a_limit(
    api_database, storage, monkeypatch, module, limiter, method, path, answer
) -> None:
    limit = getattr(importlib.import_module(f"app.transport.http.{module}"), limiter)
    monkeypatch.setattr(limit, "_limit", 2)
    alice = await member(api_database, "alice")
    headers = {"authorization": f"Bearer {alice.token}"} if module == "exports" else {}
    home, other = _two_networks()

    async def ask(host: str) -> int:
        return (await app_request_raw(method, path, headers=headers, client_host=host))[0]

    first, second, third = [await ask(f"{home}{n}") for n in range(1, 4)]
    assert first == second != 429
    assert answer in (None, first)
    assert third == 429
    assert await ask(f"{other}1") == first


async def test_sign_in_counts_addresses_of_one_network_together(api_database) -> None:
    wrong = {"username": "nobody-here", "password": "not-the-password"}
    home, other = _two_networks()
    one = [f"{home}{n:x}" for n in range(1, 32)]
    statuses = await _statuses(one, "POST", "/api/auth/login", wrong)
    assert set(statuses[:30]) == {401}
    assert statuses[30] == 429
    assert await _statuses([f"{other}1"], "POST", "/api/auth/login", wrong) == [401]
