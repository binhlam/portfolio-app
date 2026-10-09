"""Serve the diagram library and editable sources only to verified admins."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse

from app.adapters.inbound.http.admin_session import require_admin_session

LOGIN_URL = "/admin/login?returnTo=%2Fdiagrams%2Findex.html"


def create_diagram_router(root: Path) -> APIRouter:
    router = APIRouter(prefix="/diagrams", include_in_schema=False)
    root = root.resolve()

    @router.get("/index.html")
    async def library(request: Request):
        try:
            await require_admin_session(request)
        except HTTPException as exc:
            if exc.status_code in (401, 403):
                return RedirectResponse(LOGIN_URL, status_code=303,
                                        headers={"Cache-Control": "no-store"})
            raise
        return FileResponse(root / "index.html", media_type="text/html",
                            headers={"Cache-Control": "private, no-store"})

    @router.get("/2026-10-09/index.html")
    async def old_library():
        return RedirectResponse("/diagrams/index.html", status_code=308,
                                headers={"Cache-Control": "no-store"})

    @router.get("/{resource:path}")
    async def source(request: Request, resource: str):
        await require_admin_session(request)
        path = (root / resource).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise HTTPException(404, "Diagram source not found")
        if path.suffix != ".puml" and path.name != "manifest.json":
            raise HTTPException(404, "Diagram source not found")
        media = "application/json" if path.suffix == ".json" else "text/plain"
        return FileResponse(path, media_type=media,
                            headers={"Cache-Control": "private, no-store"})

    return router
