"""backend-kit's workspace picture routes: a workspace's owners and editors
set and remove its picture, every member is served it.

Workspace management is the browser session's (``jwt_workspace_config``,
``get_jwt_user``), never an API token's, as the rest of /workspaces."""

from __future__ import annotations

from inator_backend_kit.workspace_avatars import (
    WorkspaceAvatarRouterConfig,
    create_workspace_avatar_router,
)

from app.transport.dependencies import jwt_workspace_config
from db.models import WorkspaceAvatar

router = create_workspace_avatar_router(
    WorkspaceAvatarRouterConfig(model=WorkspaceAvatar, workspaces=jwt_workspace_config)
)
