"""The shop a workspace has recorded for a site: Purchase & warranty's Shop,
filled in from a Link pasted into the form."""

from __future__ import annotations

from urllib.parse import urlsplit

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Thing


def _on_domain(link: str, domain: str) -> bool:
    """Whether ``link``'s host is ``domain`` or one of its subdomains."""

    try:
        host = (urlsplit(link).hostname or "").rstrip(".")
    except ValueError:
        return False
    return host == domain or host.endswith(f".{domain}")


async def shop_for_domain(
    domain: str, workspace: OperationContext, db: AsyncSession
) -> dict[str, str | None]:
    """The Shop most often recorded on the workspace's Things whose Link is on
    ``domain`` (its registrable domain, ``aliexpress.com``), in any case; on a
    tie the one on the Thing added last. ``None`` when no such Thing has one."""

    rows = await db.execute(
        select(Thing.vendor, Thing.link, Thing.created_at, Thing.id)
        .where(
            Thing.workspace_id == workspace.workspace_id,
            Thing.vendor.is_not(None),
            Thing.link.is_not(None),
            func.lower(Thing.link).contains(domain, autoescape=True),
        )
        .order_by(Thing.created_at, Thing.id)
    )
    # Per shop, case aside: how many Things name it, and the latest spelling.
    shops: dict[str, tuple[int, int, str]] = {}
    for order, (vendor, link, _created, _id) in enumerate(rows):
        shop = vendor.strip()
        if not shop or not _on_domain(link, domain):
            continue
        count = shops.get(shop.casefold(), (0, 0, shop))[0]
        shops[shop.casefold()] = (count + 1, order, shop)
    if not shops:
        return {"shop": None}
    _count, _order, shop = max(shops.values())
    return {"shop": shop}
