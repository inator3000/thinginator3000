"""An invite as Settings → Invites makes one, for tests that register accounts.

Thinginator keeps only an invite's hash, and while no account exists
registration takes the bootstrap code instead of an invite. So the invite is
made by the instance's admin: an account that exists before the test's own
registrations, which therefore run in invite mode as they do in production.
"""

from __future__ import annotations

from inator_backend_kit import generate_invite_code, hash_invite_code
from inator_backend_kit.invite_codes import invite_code_hint
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import InviteCode, User

PREFIX = "THING"
ADMIN = "instance-admin"


async def admins_invite(db: AsyncSession) -> str:
    """An unused invite code the admin made, committed; the plaintext, once."""

    admin = await db.scalar(select(User).where(User.username == ADMIN))
    if admin is None:
        # Never signs in: its password hash matches no password.
        admin = User(username=ADMIN, password_hash="!", is_admin=True)
        db.add(admin)
        await db.flush()
    code = generate_invite_code(PREFIX)
    db.add(
        InviteCode(
            code=hash_invite_code(code, PREFIX),
            code_hint=invite_code_hint(code, PREFIX),
            created_by_user_id=admin.id,
        )
    )
    await db.commit()
    return code
