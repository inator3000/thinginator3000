"""Who counts as one client where the app limits requests per client."""

from __future__ import annotations

from inator_backend_kit import ipv6_prefix_client_key

# An IPv6 subscriber has a whole /64 of addresses: counted by address, they
# would never reach a limit.
client_key = ipv6_prefix_client_key()
