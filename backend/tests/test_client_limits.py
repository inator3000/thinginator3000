"""Per-client limits count an IPv6 /64, which one subscriber has whole, as one client."""

from __future__ import annotations

from secrets import randbelow

import pytest

from tests.app_http import app_request

pytestmark = pytest.mark.asyncio


def _two_networks() -> tuple[str, str]:
    """Two /64 networks no other test has asked from (the limits outlive a test)."""

    site = f"2001:db8:{randbelow(0xFFFF):x}"
    return f"{site}:1::", f"{site}:2::"


async def _statuses(hosts: list[str], method: str, path: str, payload: dict | None = None):
    return [
        (await app_request(method, path, payload=payload, client_host=host))[0] for host in hosts
    ]


async def test_a_public_list_counts_addresses_of_one_network_together(
    api_database, monkeypatch
) -> None:
    from app.transport.http.public_lists import public_list_rate_limit

    monkeypatch.setattr(public_list_rate_limit, "_limit", 2)
    path = f"/api/public/lists/{'A' * 43}"
    home, other = _two_networks()
    one = [f"{home}{n}" for n in range(1, 4)]
    assert await _statuses(one, "GET", path) == [404, 404, 429]
    assert await _statuses([f"{other}1"], "GET", path) == [404]


async def test_sign_in_counts_addresses_of_one_network_together(api_database) -> None:
    wrong = {"username": "nobody-here", "password": "not-the-password"}
    home, other = _two_networks()
    one = [f"{home}{n:x}" for n in range(1, 32)]
    statuses = await _statuses(one, "POST", "/api/auth/login", wrong)
    assert set(statuses[:30]) == {401}
    assert statuses[30] == 429
    assert await _statuses([f"{other}1"], "POST", "/api/auth/login", wrong) == [401]
