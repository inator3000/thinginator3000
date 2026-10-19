from fastapi import APIRouter

from app.transport.http import classes, things, workspaces

router = APIRouter()
router.include_router(workspaces.router, prefix="/api")
router.include_router(things.router, prefix="/api")
router.include_router(classes.router, prefix="/api")
