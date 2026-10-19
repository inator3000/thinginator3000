from fastapi import APIRouter

from app.transport.http import things, workspaces

router = APIRouter()
router.include_router(workspaces.router, prefix="/api")
router.include_router(things.router, prefix="/api")
