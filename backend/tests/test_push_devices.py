"""Settings → Notifications → Devices: one account cannot see, rename,
remove or test another account's devices, through Thinginator's own app.

The device routes are backend-kit's (``test_push_devices`` there covers each
route); this holds that Thinginator mounts them behind its own sign-in and
its own push store, so a signed-in account reaches only its own browsers.
Every refusal here is decided before anything is sent, so no push service is
dialled.
"""

from __future__ import annotations

import base64
import os
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from inator_backend_kit import hash_password
from inator_backend_kit.push import PushSubscriptionInfo, endpoint_digest

from app.infrastructure import notifications
from db.base import Base
from db.models import User
from db.session import get_engine, get_session
from tests.app_http import app_request

PASSWORD = "device-list-password"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _browser(name: str) -> PushSubscriptionInfo:
    public = (
        ec.generate_private_key(ec.SECP256R1())
        .public_key()
        .public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )
    return PushSubscriptionInfo(
        f"https://fcm.googleapis.com/fcm/send/{name}-{uuid4().hex}",
        _b64(public),
        _b64(os.urandom(16)),
    )


async def _account(label: str):
    username = f"{label}-{uuid4().hex[:10]}"
    async with get_session()() as db:
        user = User(
            username=username,
            email=f"{username}@example.test",
            password_hash=hash_password(PASSWORD),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    status, payload, _cookies = await app_request(
        "POST", "/api/auth/login", payload={"username": username, "password": PASSWORD}
    )
    assert status == 200
    return user.id, {"authorization": f"Bearer {payload['access_token']}"}


@pytest.mark.asyncio
async def test_an_account_reaches_only_its_own_devices() -> None:
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)

    alice_id, alice = await _account("alice")
    bob_id, bob = await _account("bob")
    store = notifications.push().store
    alice_phone, bob_laptop = _browser("alice-phone"), _browser("bob-laptop")
    await store.save_device(alice_id, alice_phone, name="Chrome · Android", resume=False)
    await store.save_device(bob_id, bob_laptop, name="Firefox · Linux", resume=False)

    status, listed, _ = await app_request("GET", "/api/push/devices", headers=alice)
    assert status == 200
    assert [(item["name"], item["endpoint_sha256"]) for item in listed] == [
        ("Chrome · Android", endpoint_digest(alice_phone.endpoint))
    ]

    (bobs,) = await store.devices(bob_id)
    path = f"/api/push/devices/{bobs.id}"
    refused = [
        await app_request("PATCH", path, payload={"name": "Mine now"}, headers=alice),
        await app_request("POST", f"{path}/test", headers=alice),
        await app_request("DELETE", path, headers=alice),
        await app_request(
            "POST", "/api/push/test", payload={"endpoint": bob_laptop.endpoint}, headers=alice
        ),
    ]
    assert [status for status, _payload, _cookies in refused] == [404, 404, 404, 404]
    assert {payload["detail"]["code"] for _status, payload, _cookies in refused} == {
        "push_device_not_found"
    }

    status, still, _ = await app_request("GET", "/api/push/devices", headers=bob)
    assert status == 200
    assert [(item["id"], item["name"], item["last_sent_at"]) for item in still] == [
        (str(bobs.id), "Firefox · Linux", None)
    ]
    assert [info.endpoint for info in await store.for_user(bob_id)] == [bob_laptop.endpoint]


@pytest.mark.asyncio
async def test_the_device_routes_need_a_signed_in_account() -> None:
    path = f"/api/push/devices/{uuid4()}"
    for method, route in (
        ("GET", "/api/push/devices"),
        ("PATCH", path),
        ("DELETE", path),
        ("POST", f"{path}/test"),
    ):
        status, _payload, _cookies = await app_request(method, route, payload={"name": "x"})
        assert status == 401, (method, route, status)
