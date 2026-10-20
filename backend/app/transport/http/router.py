from fastapi import APIRouter

from app.transport.http import (
    classes,
    file_uploads,
    files,
    import_uploads,
    imports,
    settings,
    things,
    workspaces,
)

router = APIRouter()
router.include_router(workspaces.router, prefix="/api")
router.include_router(things.router, prefix="/api")
router.include_router(classes.router, prefix="/api")
router.include_router(files.router, prefix="/api")
router.include_router(file_uploads.router, prefix="/api")
router.include_router(import_uploads.router, prefix="/api")
router.include_router(imports.router, prefix="/api")
router.include_router(settings.router, prefix="/api")
