"""``GET /api/things/shop-suggestion``: the Shop a workspace has recorded for a
site, which the form fills in when a Link on it is pasted.
"""

from __future__ import annotations

import pytest

from tests.test_workspaces_api import call_in, joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _shop(who, domain: str):
    return (await who.ok("GET", "/api/things/shop-suggestion", domain=domain))["shop"]


async def test_the_shop_named_most_often_for_the_site_wins(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Cable", vendor="ali", link="https://www.aliexpress.com/item/1.html")
    await alice.thing("Fan", vendor="Ali", link="https://s.click.aliexpress.com/e/_x")
    await alice.thing("Lamp", vendor="AliExpress", link="https://aliexpress.com/item/2.html")
    # Another site with the name inside its own, and a Thing with no Shop.
    await alice.thing("Mouse", vendor="Fake", link="https://notaliexpress.com/item/3")
    await alice.thing("Mat", vendor="Fake", link="https://aliexpress.com.evil.net/item/4")
    await alice.thing("Bag", link="https://aliexpress.com/item/5.html")

    # "Ali" twice in any case, the later spelling.
    assert await _shop(alice, "aliexpress.com") == "Ali"
    assert await _shop(alice, "notaliexpress.com") == "Fake"
    assert await _shop(alice, "rozetka.com.ua") is None


async def test_a_site_with_a_name_in_another_script_is_found(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Kettle", vendor="Лайка", link="https://лайка.укр/чайник")
    await alice.thing("Pan", vendor="лайка", link="https://shop.ЛАЙКА.укр/pan")
    await alice.thing("Cup", vendor="Lajka", link="https://xn--80aa0aec.xn--j1amh/cup")
    await alice.thing("Plate", vendor="Other", link="https://інша.укр/plate")
    # The domain as the browser reads the host: in punycode.
    assert await _shop(alice, "xn--80aa0aec.xn--j1amh") == "лайка"


async def test_a_tie_goes_to_the_thing_added_last(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Cable", vendor="Rozetka UA", link="https://rozetka.com.ua/p1/")
    await alice.thing("Fan", vendor="Rozetka", link="https://m.rozetka.com.ua/p2/")
    assert await _shop(alice, "rozetka.com.ua") == "Rozetka"

    await alice.thing("Lamp", vendor="Rozetka UA", link="https://rozetka.com.ua/p3/")
    assert await _shop(alice, "rozetka.com.ua") == "Rozetka UA"


async def test_only_the_workspaces_own_things_are_read(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    await bob.thing("Cable", vendor="Bob's Ali", link="https://aliexpress.com/item/1.html")
    assert await _shop(alice, "aliexpress.com") is None

    # A viewer of the workspace reads it; someone outside it does not.
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    status, _body, _ = await call_in(
        alice,
        workshop,
        "POST",
        "/api/things",
        {"name": "Saw", "vendor": "Epicentr", "link": "https://epicentrk.ua/shop/saw/"},
    )
    assert status < 300
    await joined(alice, carol, workshop, "viewer")
    status, body, _ = await call_in(
        carol, workshop, "GET", "/api/things/shop-suggestion?domain=epicentrk.ua"
    )
    assert (status, body) == (200, {"shop": "Epicentr"})
    status, _body, _ = await call_in(
        bob, workshop, "GET", "/api/things/shop-suggestion?domain=epicentrk.ua"
    )
    assert status == 404


@pytest.mark.parametrize("domain", ["", "aliexpress", "AliExpress.com", "%.com", "a_b.com"])
async def test_what_is_no_domain_is_refused(api_database, domain) -> None:
    alice = await member(api_database, "alice")
    status, _body, _ = await alice.call("GET", "/api/things/shop-suggestion", domain=domain)
    assert status == 422
