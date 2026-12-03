from __future__ import annotations

from functools import lru_cache

from inator_backend_kit import (
    OperationContext,
    SQLAlchemyUnitOfWorkFactory,
    WorkspaceConfig,
    create_backend_dependencies,
    create_workspace_dependency_bundle,
    operation_context_from_workspace,
)
from inator_backend_kit import (
    make_workspace_operation_dependency as _make_workspace_operation_dependency,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app import config
from app.application.classes import starter
from app.application.thing_query.today import searching_as
from app.infrastructure import notifications
from app.ports.files import FileLimits
from app.ports.imports import ImportLimits
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    ApiToken,
    BrowserSession,
    User,
    Workspace,
    WorkspaceAvatar,
    WorkspaceMembership,
)
from db.session import get_session

_deps = create_backend_dependencies(
    user_model=User,
    token_model=ApiToken,
    session_factory=get_session(),
    browser_session_model=BrowserSession,
)
SECURITY = _deps.security
get_db = _deps.get_db
get_jwt_user = _deps.get_jwt_user
get_current_user = _deps.get_current_user
get_api_token_user = _deps.get_api_token_user

_workspace_dependencies = create_workspace_dependency_bundle(
    workspace_model=Workspace,
    membership_model=WorkspaceMembership,
    dependencies=_deps,
    # Each workspace on /auth/me and GET /workspaces with its picture's URL
    # (``avatar``, backend-kit ``workspace_avatars``), null without one.
    workspace_avatar_model=WorkspaceAvatar,
    # A new personal workspace is "<name>'s workspace" (backend-kit 1.12's
    # default), so a switcher shared with others tells them apart. An existing
    # one keeps its name.
)

jwt_workspace_config: WorkspaceConfig = _workspace_dependencies.jwt_config
get_jwt_workspace = _workspace_dependencies.get_jwt_workspace
get_current_workspace = _workspace_dependencies.get_current_workspace
_provision_personal_workspace = _workspace_dependencies.provision_personal_workspace


async def provision_personal_workspace(
    user, db: AsyncSession, *, starter_classes: bool | None = None
):
    """The kit's personal workspace of a user who registers, with the starter
    classes while it has none (``starter.seed``), in the registration's
    transaction. ``starter_classes`` overrides ``THING_STARTER_CLASSES`` (a
    demo's reset makes its own classes)."""

    workspace = await _provision_personal_workspace(user, db)
    enabled = config.THING_STARTER_CLASSES if starter_classes is None else starter_classes
    await starter.seed(db, workspace.id, enabled=enabled)
    return workspace


workspace_me_extra = _workspace_dependencies.workspace_me_extra


def _operation(workspace) -> OperationContext:
    """The kit's operation context; the request's searches read ``today`` as
    its account's day (``thing_query.today``)."""

    operation = operation_context_from_workspace(workspace)
    searching_as(operation.actor_id)
    return operation


def make_workspace_operation_dependency(*args, **kwargs):
    """The kit's workspace dependency, noting the account for the search."""

    return _make_workspace_operation_dependency(*args, project_operation=_operation, **kwargs)


# The request policy of the workspace's own routes: every member reads, owners
# and editors write.
get_thing_context = make_workspace_operation_dependency(
    get_current_workspace,
    get_db,
    read_methods={"GET", "HEAD", "OPTIONS"},
    write_roles={"owner", "editor"},
    close_authorization_transaction=False,
)


# The dashboards' routes: every member reads, and writes too (a viewer has
# dashboards of their own); the application decides per dashboard (a shared
# one is its owners' and editors' to change, an own one its member's).
get_dashboard_context = make_workspace_operation_dependency(
    get_current_workspace,
    get_db,
    read_methods={"GET", "HEAD", "OPTIONS"},
    write_roles={"owner", "editor", "viewer"},
    close_authorization_transaction=False,
)


# Imports write a whole inventory into the workspace: its owners only, for
# reading the imports as well (a preview shows what the archive holds).
get_import_context = make_workspace_operation_dependency(
    get_current_workspace,
    get_db,
    read_methods=(),
    write_roles={"owner"},
    close_authorization_transaction=False,
)


# An export carries a whole inventory, its documents and history out of the
# workspace: its owners and editors, for a GET as well.
get_export_context = make_workspace_operation_dependency(
    get_current_workspace,
    get_db,
    read_methods=(),
    write_roles={"owner", "editor"},
    close_authorization_transaction=False,
)


# A workspace's settings: every member reads them, its owners change them.
get_settings_context = make_workspace_operation_dependency(
    get_current_workspace,
    get_db,
    read_methods={"GET", "HEAD", "OPTIONS"},
    write_roles={"owner"},
    close_authorization_transaction=False,
)


def get_push_available() -> bool:
    """Whether this server sends Web Push at all: always, with the
    installation's key (kept for clients that still ask)."""

    return notifications.installation().push is not None


def mutation_uow_factory(db: AsyncSession) -> UnitOfWorkFactory:
    """Compose the request session with the shared SQLAlchemy UoW adapter."""

    return SQLAlchemyUnitOfWorkFactory(db)


@lru_cache(maxsize=1)
def get_file_limits() -> FileLimits:
    """The deployment's file limits, read once (a dependency tests may override)."""

    return FileLimits(
        max_bytes=config.THING_FILE_MAX_BYTES,
        photos_max=config.THING_PHOTOS_MAX,
        documents_max=config.THING_DOCUMENTS_MAX,
    )


def get_export_max_json_bytes() -> int:
    """How much JSON one export may prepare (a dependency tests may override)."""

    return config.THING_EXPORT_MAX_JSON_BYTES


@lru_cache(maxsize=1)
def get_import_limits() -> ImportLimits:
    """The deployment's import limits, read once (a dependency tests may override)."""

    return ImportLimits(
        max_bytes=config.THING_IMPORT_MAX_BYTES,
        max_entries=config.THING_IMPORT_MAX_ENTRIES,
        max_uncompressed_bytes=config.THING_IMPORT_MAX_UNCOMPRESSED_BYTES,
        max_json_bytes=config.THING_IMPORT_MAX_JSON_BYTES,
        max_json_containers=config.THING_IMPORT_MAX_JSON_CONTAINERS,
        max_things=config.THING_IMPORT_MAX_THINGS,
    )
