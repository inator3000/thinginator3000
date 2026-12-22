import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from inator_backend_kit import (
    DEFAULT_INATOR_SPA_PERMISSIONS_POLICY,
    SupervisedWorkers,
    bootstrap_from_env,
    browser_session_config_from_env,
    create_auth_bundle,
    inator_spa_delivery,
    setup_inator_app,
)
from inator_backend_kit.avatars import avatar_me_extra
from inator_backend_kit.dependency_error_responses import (
    DATABASE_BUSY_RESPONSE,
    declare_dependency_error_responses,
)
from inator_backend_kit.http_errors import install_application_error_handler
from inator_backend_kit.oidc import oidc_config_from_env
from inator_backend_kit.preferences import preferences_me_extra

from app import access_log, config
from app.application.accounts.rules import account_row
from app.application.imports import runner as import_runner
from app.application.things import auto_names, bulk_edit
from app.application.workspaces.commands import revoke_open_invites
from app.infrastructure import notifications
from app.infrastructure.file_store import get_file_store
from app.infrastructure.import_archives import get_import_archives
from app.transport.dependencies import (
    _deps,
    get_db,
    get_file_limits,
    get_import_limits,
    get_jwt_workspace,
    provision_personal_workspace,
    workspace_me_extra,
)
from app.transport.http import public_list_page
from app.transport.http.clients import client_key
from app.transport.http.demo import DemoGuard
from app.transport.http.public_lists import PublicListHeaders
from app.transport.http.router import router as api_router
from app.transport.http.search_day import SearchDayScope
from app.transport.http_errors import APPLICATION_ERROR_CATALOG
from db.models import (
    ApiToken,
    BrowserSession,
    InviteCode,
    KitSetting,
    OidcIdentity,
    User,
    UserAvatar,
    UserPreferences,
)
from db.session import dispose_database, get_session

# Seconds between two looks for a queued import while none waits.
IMPORT_POLL_SECONDS = 2.0
workers = SupervisedWorkers()


async def import_worker() -> None:
    """Run queued imports one after another (one process, one worker)."""

    while True:
        ran = await import_runner.run_next(
            get_session(),
            get_import_archives(),
            get_file_store(),
            get_file_limits(),
            get_import_limits(),
        )
        if not ran:
            await asyncio.sleep(IMPORT_POLL_SECONDS)


# Seconds between two looks for Things a class change may have renamed.
AUTO_NAMES_POLL_SECONDS = 2.0


async def auto_names_worker() -> None:
    """Rename the auto-named Things a class change marked, a batch at a time."""

    while True:
        handled = await auto_names.refresh_stale(get_session())
        if handled < auto_names.BATCH:
            await asyncio.sleep(AUTO_NAMES_POLL_SECONDS)


# Seconds between two looks for bulk edits too old to undo.
BULK_EDIT_PRUNE_SECONDS = 3600.0


async def bulk_edit_prune_worker() -> None:
    """Delete what bulk edits kept for an undo that is past its time."""

    while True:
        deleted = await bulk_edit.prune(get_session())
        if deleted < bulk_edit.PRUNE_BATCH:
            await asyncio.sleep(BULK_EDIT_PRUNE_SECONDS)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Compose mounts the directory; a local run gets it created. A failure
    # here is left to /api/ready, which checks the directory's free space.
    try:
        get_file_store().ensure_root()
    except OSError:
        pass
    wired = notifications.installation()
    # The kit's notification-delivery (every 10 s), notification-prune (daily)
    # and daily-notices (every 5 min: the day's maintenance notices).
    jobs = {
        "imports": import_worker,
        "auto-names": auto_names_worker,
        "bulk-edit-prune": bulk_edit_prune_worker,
        **wired.periodic_jobs(),
    }
    await workers.start(jobs)
    try:
        yield
    finally:
        await workers.stop()
        # Closes the push and ntfy senders' clients.
        await wired.aclose()
        await dispose_database()


# The kit's policy, but the camera for the app's own origin: Scan reads labels'
# QR codes with it (frontend views/things/ScanView.vue). Derived, so a feature
# the kit turns off later stays off here too.
PERMISSIONS_POLICY = DEFAULT_INATOR_SPA_PERMISSIONS_POLICY.replace("camera=()", "camera=(self)")
if PERMISSIONS_POLICY == DEFAULT_INATOR_SPA_PERMISSIONS_POLICY:
    raise RuntimeError("the kit's permissions policy no longer turns the camera off as camera=()")

access_log.install()

app = FastAPI(
    title="thinginator3000",
    lifespan=lifespan,
)
application_error_handler = install_application_error_handler(
    app,
    catalog=APPLICATION_ERROR_CATALOG,
)
app.include_router(api_router)
# Statements are bounded unless DB_STATEMENT_TIMEOUT_SECONDS=0: one the database
# cancels answers 503 database_busy with Retry-After, on any route that opens a
# session. The kit answers it; this lists it in the OpenAPI document.
declare_dependency_error_responses(get_db, DATABASE_BUSY_RESPONSE)

# Single sign-on: off until OIDC_ISSUER and OIDC_CLIENT_ID are set
# (docs/administration/sso.md); Settings → Registration shows it read-only. A value that
# cannot be used stops the app at startup with the variable's name.
sso = oidc_config_from_env(OidcIdentity)


async def end_invites_of_disabled(user, db) -> None:
    """An account's open workspace invites end when an admin disables it."""

    await revoke_open_invites(db, user.id)


auth = create_auth_bundle(
    user_model=User,
    invite_model=InviteCode,
    token_model=ApiToken,
    dependencies=_deps,
    token_prefix="thing_",
    # No ``avatar_url``: a picture is uploaded or comes with single sign-on.
    profile_fields=("locale", "email"),
    after_register_fn=provision_personal_workspace,
    # The workspaces, the account's picture (``avatar``, and with ``oidc``
    # whether single sign-on brought it: ``avatar_source``,
    # ``avatar_sso_label`` for Settings → Account) and how it wants dates
    # and times written (``preferences``).
    me_extra_fn=preferences_me_extra(
        UserPreferences, avatar_me_extra(UserAvatar, workspace_me_extra, oidc=sso)
    ),
    get_current_workspace=get_jwt_workspace,
    # A token acts in the workspace picked when it was made (POST /tokens
    # workspaceId, under the same membership rule; viewers may mint, the
    # token acting with their role), and Settings → API tokens lists the
    # account's tokens of every workspace it is in, each naming its own.
    token_every_workspace=True,
    # Invites read THING-XXXX-XXXX-XXXX and are stored only hashed.
    invite_code_prefix="THING",
    # The instance admin's accounts and settings (/admin). Thinginator deletes
    # no accounts (no delete_user_fn); each account row says so in its words
    # (app/application/accounts/rules.py), after the kit's own flags.
    setting_model=KitSetting,
    admin_user_row_fn=account_row,
    disable_user_fn=end_invites_of_disabled,
    rate_limit_client_key=client_key,
    # Each account row carries its picture (``avatar``) for the Users page;
    # can_view_avatar lets the admin see every account's.
    avatar_model=UserAvatar,
    # The first account registers with BOOTSTRAP_CODE and is the admin. With
    # no account and no code the app refuses to start; once accounts exist
    # the variable is ignored.
    bootstrap=bootstrap_from_env(),
    browser_session=browser_session_config_from_env(
        cookie_name="thinginator_refresh_token",
        session_model=BrowserSession,
    ),
    oidc=sso,
)
# A public demo's refusals (THING_DEMO=1; app/transport/http/demo.py), added
# before the kit's middleware so its answers carry the kit's headers too.
app.add_middleware(DemoGuard)
setup_inator_app(
    app,
    auth=auth,
    get_db=get_db,
    invite_model=InviteCode,
    log_prefix="[thinginator3000]",
    static_dir=config.STATIC_DIR,
    cors_origins=config.CORS_ORIGINS,
    delivery=inator_spa_delivery(permissions_policy=PERMISSIONS_POLICY),
    # 503 while the file store's filesystem is below DISK_RESERVE_BYTES.
    readiness_checks=(get_file_store().guard.readiness_check, workers.readiness_check),
)
# Outside the kit's delivery headers: a public list link's page and API are
# never kept, indexed or sent on as a referrer (app/transport/http/public_lists.py).
app.add_middleware(PublicListHeaders)
# A request's searches read ``today`` as its own account's day, never as the
# one a request before it in the same task noted (app/transport/http/search_day.py).
app.add_middleware(SearchDayScope)
# After the kit's SPA fallback, which leaves /l/<token> to it: the page with
# the list's name for link previews (app/transport/http/public_list_page.py).
app.include_router(public_list_page.router)
