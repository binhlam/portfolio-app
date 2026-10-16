import asyncio
import uuid
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.application.use_cases.answer_project_question import AnswerProjectQuestion, ChatFailure
from app.application.use_cases.projects import (
    GetProject,
    ListProjects,
    ReorderProjects,
    SaveProject,
)
from app.domain.project import Evidence, InvalidProjectOrder, Project, ProjectNotFound, Section


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    project_id: str | None = Field(None, max_length=100)


class ProjectSaveRequest(BaseModel):
    id: str
    title: str
    summary: str
    year: str
    context: str
    project_type: str = "Academic project"
    technologies: list[str]
    thumbnail: str
    contributions: list[str]
    sections: list[dict]
    evidence: list[dict]
    limitations: list[str]
    status: str
    body_html: str | None = None
    archive: bool = False
    display_order: int = 0


class ProjectOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_type: Literal["Academic project", "Professional project"]
    project_ids: list[Annotated[str, StringConstraints(min_length=1, max_length=100)]] = Field(max_length=1000)


def create_router(
    get_project: GetProject,
    list_projects: ListProjects,
    save_project: SaveProject,
    answer: AnswerProjectQuestion,
    reorder_projects: ReorderProjects | None = None,
    media_storage: MediaStorageAdapter | None = None,
    grafana_public_url: str = "https://grafana.yourdomain.dev",
) -> APIRouter:
    router = APIRouter(prefix="/api")
    chat_slots = asyncio.Semaphore(2)
    storage = media_storage or MediaStorageAdapter(use_s3=False)

    @router.get("/admin/monitoring")
    async def get_monitoring_config(request: Request):
        url = getattr(request.app.state, "grafana_public_url", grafana_public_url)
        return {
            "grafana_url": url,
            "media_storage_mode": storage.storage_mode,
        }

    @router.get("/projects")
    async def projects(request: Request, status: str | None = "published", include_archived: bool = False):
        if status != "published" or include_archived:
            auth = request.headers.get("Authorization")
            if not auth:
                raise HTTPException(401, detail={"code": "unauthorized", "message": "Missing token."})

            if "ltp0374-admin-token" not in auth:
                raise HTTPException(401, detail={"code": "unauthorized", "message": "Invalid token."})

        items = await list_projects.execute(status=status, include_archived=include_archived)
        return [storage.resolve_project_dict(project.to_dict()) for project in items]

    @router.post("/projects/order")
    async def reorder_project_endpoint(request: Request, body: ProjectOrderRequest):
        from app.adapters.inbound.http.admin_session import require_admin_session
        await require_admin_session(request)
        use_case = reorder_projects or ReorderProjects(list_projects.repository)
        try:
            items = await use_case.execute(body.project_type, body.project_ids)
            return [storage.resolve_project_dict(project.to_dict()) for project in items]
        except InvalidProjectOrder as exc:
            raise HTTPException(409, detail={"code": "order_conflict", "message": str(exc)}) from exc

    @router.get("/projects/{project_id}")
    async def project(project_id: str):
        try:
            item = await get_project.execute(project_id)
            return storage.resolve_project_dict(item.to_dict())
        except ProjectNotFound as exc:
            raise HTTPException(404, detail={"code": "project_not_found", "message": "Project not found."}) from exc

    @router.put("/projects/{project_id}")
    async def save_project_endpoint(project_id: str, body: ProjectSaveRequest):
        if project_id != body.id:
            raise HTTPException(400, detail={"code": "id_mismatch", "message": "ID mismatch."})
        import re
        body_html = body.body_html
        if body_html:
            body_html = re.sub(
                r'<a[^>]*href="(https://drive\.google\.com/file/d/[a-zA-Z0-9_-]+/preview)"[^>]*>.*?</a>',
                r'<br/><iframe class="ql-video" src="\1" style="width: 100%; height: 450px; border-radius: 8px; border: none;"></iframe><br/>',
                body_html,
            )
            body_html = re.sub(
                r'<a[^>]*href="(https://www\.youtube\.com/embed/[a-zA-Z0-9_-]+)"[^>]*>.*?</a>',
                r'<br/><iframe class="ql-video" src="\1" style="width: 100%; height: 450px; border-radius: 8px; border: none;"></iframe><br/>',
                body_html,
            )

        project_entity = Project(
            id=body.id,
            title=body.title,
            summary=body.summary,
            year=body.year,
            context=body.context,
            project_type=body.project_type,
            technologies=tuple(body.technologies),
            thumbnail=body.thumbnail,
            contributions=tuple(body.contributions),
            sections=tuple(Section(item["heading"], tuple(item.get("paragraphs", []))) for item in body.sections),
            evidence=tuple(Evidence(**item) for item in body.evidence),
            limitations=tuple(body.limitations),
            status=body.status,
            body_html=body_html,
            archive=body.archive,
        )
        saved = await save_project.execute(project_entity)
        return storage.resolve_project_dict(saved.to_dict())

    @router.post("/upload")
    @router.post("/admin/media/upload")
    async def upload_file(file: UploadFile = File(...)):
        content_type = file.content_type or ""
        if not (content_type.startswith("image/") or content_type.startswith("video/")):
            raise HTTPException(400, "File must be an image or video")
        ext = file.filename.split(".")[-1] if file.filename and "." in file.filename else "bin"
        filename = f"{uuid.uuid4().hex}.{ext}"
        try:
            return storage.store_media(filename, content_type, file.file)
        except RuntimeError as exc:
            raise HTTPException(503, detail={"code": "s3_not_configured", "message": str(exc)}) from exc

    @router.post("/chat")
    async def chat(body: ChatRequest):
        if body.project_id:
            try:
                await get_project.execute(body.project_id)
            except ProjectNotFound as exc:
                raise HTTPException(404, detail={"code": "project_not_found", "message": "Project not found."}) from exc
        try:
            await asyncio.wait_for(chat_slots.acquire(), timeout=0.1)
        except TimeoutError as exc:
            raise HTTPException(429, detail={"code": "busy", "message": "Two questions are already being answered. Try again shortly."}) from exc
        try:
            async with asyncio.timeout(80):
                return asdict(await answer.execute(body.question, body.project_id))
        except ChatFailure as exc:
            status = 503 if exc.code in {"missing_api_key", "quota_exceeded", "tool_unavailable"} else 502
            raise HTTPException(status, detail={
                "code": exc.code, "message": str(exc), "request_id": exc.request_id,
                "trace": [asdict(event) for event in exc.trace],
            }) from exc
        except TimeoutError as exc:
            raise HTTPException(504, detail={"code": "timeout", "message": "The request took too long. Please try again."}) from exc
        finally:
            chat_slots.release()

    return router
