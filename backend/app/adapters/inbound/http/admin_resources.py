from fastapi import APIRouter, Request

from app.adapters.inbound.http.admin_session import require_admin_session


def create_admin_resources_router(store, settings, media_storage):
    router = APIRouter(prefix="/api/admin")

    @router.get("/dashboards")
    async def dashboards(request: Request):
        await require_admin_session(request)
        return await store.read("dashboard")

    @router.get("/diagrams")
    async def diagrams(request: Request):
        await require_admin_session(request)
        return await store.read("diagrams")

    return router
