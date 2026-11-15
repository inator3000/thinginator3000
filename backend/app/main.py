import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace

from fastapi import FastAPI
from inator_backend_kit import (
    SupervisedWorkers,
    bootstrap_from_env,
    browser_session_config_from_env,
    create_auth_bundle,
    inator_spa_delivery,
    setup_inator_app,
)
from inator_backend_kit.admin import AdminConfig
from inator_backend_kit.dependency_error_responses import (
    DATABASE_BUSY_RESPONSE,
    declare_dependency_error_responses,
)
from inator_backend_kit.http_errors import install_application_error_handler

from app import config
from app.application.imports import runner as import_runner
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
from app.transport.http import admin as admin_routes
from app.transport.http.router import router as api_router
from app.transport.http_errors import APPLICATION_ERROR_CATALOG
from db.models import ApiToken, BrowserSession, InviteCode, KitSetting, User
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


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Compose mounts the directory; a local run gets it created. A failure
    # here is left to /api/ready, which checks the directory's free space.
    try:
        get_file_store().ensure_root()
    except OSError:
        pass
    await workers.start({"imports": import_worker})
    try:
        yield
    finally:
        await workers.stop()
        await dispose_database()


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

# The instance admin's accounts and settings: one config the bundle and
# Thinginator's account routes (app/transport/http/admin.py) are both built
# from, so what the bundle is given reaches both.
admin_config = AdminConfig(
    user_model=User,
    setting_model=KitSetting,
    get_db=_deps.get_db,
    get_current_user=_deps.get_jwt_user,
    session_model=BrowserSession,
    token_model=ApiToken,
    # The lifetime Settings → Invites preselected before admins could set it.
    invite_default_expires_in="30d",
    invite_has_expiry=hasattr(InviteCode, "expires_at"),
)
auth = create_auth_bundle(
    user_model=admin_config.user_model,
    invite_model=InviteCode,
    token_model=admin_config.token_model,
    dependencies=_deps,
    token_prefix="thing_",
    profile_fields=("avatar_url", "locale", "email"),
    after_register_fn=provision_personal_workspace,
    me_extra_fn=workspace_me_extra,
    get_current_workspace=get_jwt_workspace,
    # Minting an API token asks for the account's current password: a token
    # outlives the browser session that creates it. Each attempt spends the
    # client's login budget (the kit default, 30 a minute), which this needs.
    token_requires_password=True,
    # Invites read THING-XXXX-XXXX-XXXX and are stored only hashed.
    invite_code_prefix="THING",
    invite_default_expires_in=admin_config.invite_default_expires_in,
    invite_max_expires_in=admin_config.invite_max_expires_in,
    setting_model=admin_config.setting_model,
    delete_user_fn=admin_config.delete_user_fn,
    # The first account registers with BOOTSTRAP_CODE and is the admin. With
    # no account and no code the app refuses to start; once accounts exist
    # the variable is ignored.
    bootstrap=bootstrap_from_env(),
    browser_session=browser_session_config_from_env(
        cookie_name="thinginator_refresh_token",
        session_model=admin_config.session_model,
    ),
)
auth = replace(auth, admin_router=admin_routes.create_router(admin_config))
setup_inator_app(
    app,
    auth=auth,
    get_db=get_db,
    invite_model=InviteCode,
    log_prefix="[thinginator3000]",
    static_dir=config.STATIC_DIR,
    cors_origins=config.CORS_ORIGINS,
    delivery=inator_spa_delivery(),
    # 503 while the file store's filesystem is below DISK_RESERVE_BYTES.
    readiness_checks=(get_file_store().guard.readiness_check, workers.readiness_check),
)
