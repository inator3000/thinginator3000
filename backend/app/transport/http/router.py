from fastapi import APIRouter

from app.transport.http import (
    avatars,
    classes,
    dashboard,
    demo,
    exports,
    file_uploads,
    files,
    import_uploads,
    imports,
    label_templates,
    lists,
    maintenance,
    maintenance_digest,
    maintenance_rules,
    notifications,
    places,
    preferences,
    public_lists,
    purchases,
    push,
    scan,
    search,
    settings,
    thing_classes,
    thing_slots,
    things,
    workspace_avatars,
    workspaces,
)

router = APIRouter()
router.include_router(workspaces.router, prefix="/api")
router.include_router(things.router, prefix="/api")
router.include_router(scan.router, prefix="/api")
router.include_router(places.router, prefix="/api")
router.include_router(dashboard.router, prefix="/api")
router.include_router(thing_classes.router, prefix="/api")
router.include_router(thing_slots.router, prefix="/api")
router.include_router(classes.router, prefix="/api")
router.include_router(files.router, prefix="/api")
router.include_router(maintenance.router, prefix="/api")
router.include_router(maintenance_digest.router, prefix="/api")
router.include_router(maintenance_rules.router, prefix="/api")
router.include_router(purchases.router, prefix="/api")
router.include_router(push.router, prefix="/api")
router.include_router(avatars.router, prefix="/api")
router.include_router(preferences.router, prefix="/api")
router.include_router(workspace_avatars.router, prefix="/api")
router.include_router(notifications.router, prefix="/api")
router.include_router(file_uploads.router, prefix="/api")
router.include_router(import_uploads.router, prefix="/api")
router.include_router(imports.router, prefix="/api")
router.include_router(exports.router, prefix="/api")
router.include_router(settings.router, prefix="/api")
router.include_router(lists.router, prefix="/api")
router.include_router(label_templates.router, prefix="/api")
router.include_router(search.router, prefix="/api")
router.include_router(public_lists.router, prefix="/api")
router.include_router(demo.router, prefix="/api")
