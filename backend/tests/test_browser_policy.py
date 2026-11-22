"""The browser policy the app's pages are served with: the camera is allowed
to the app's own origin, for Scan (``/scan``), and to no page it frames or
links; the other powerful features stay off, as the kit's policy has them."""

from __future__ import annotations

import pytest
from inator_backend_kit import DEFAULT_INATOR_SPA_PERMISSIONS_POLICY

from tests.app_http import app_request_raw

pytestmark = pytest.mark.asyncio


def _features(policy: str) -> dict[str, str]:
    return dict(part.strip().split("=", 1) for part in policy.split(","))


async def test_scan_may_use_the_camera_on_the_apps_own_origin_only() -> None:
    # The policy is on every response the app sends, its pages' shell too.
    _, headers, _ = await app_request_raw("GET", "/scan")
    features = _features({k.lower(): v for k, v in headers}["permissions-policy"])
    kit = _features(DEFAULT_INATOR_SPA_PERMISSIONS_POLICY)
    assert features == {**kit, "camera": "(self)"}
