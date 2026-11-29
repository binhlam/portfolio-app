import asyncio
import uuid
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.adapters.inbound.http.admin_schemas import Category, ProjectCreate
from app.adapters.inbound.http.admin_session import has_admin_session, require_admin_session
from app.adapters.inbound.http.visitor_chat_routes import capture_chat
from app.adapters.outbound.content import normalize_project
from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.adapters.request_context import chat_session
from app.application.use_cases.answer_project_question import AnswerProjectQuestion, ChatFailure
from app.application.use_cases.projects import (
    GetProject,
    ListProjects,
    ReorderProjects,
    SaveProject,
)
from app.application.use_cases.public_queries import public_project
from app.domain.project import Evidence, InvalidProjectOrder, Project, ProjectNotFound, Section


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    project_id: str | None = Field(None, max_length=100)
    source: Literal["typed", "suggested"] = "typed"
    # Random per-tab chat session from the browser; groups questions in observability only.
    session_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,64}$")] | None = None


class ProjectSaveRequest(ProjectCreate):
    body_html: str | None = None
    display_order: int = Field(default=0, ge=0)
    revision: int = Field(ge=0)


class ProjectOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_type: Category
    project_ids: list[Annotated[str, StringConstraints(min_length=1, max_length=100)]] = Field(
        max_length=1000
    )


def create_router(
    get_project: GetProject,
    list_projects: ListProjects,
    save_project: SaveProject,
    answer: AnswerProjectQuestion,
    reorder_projects: ReorderProjects | None = None,
    media_storage: MediaStorageAdapter | None = None,
    grafana_public_url: str = "https://grafana.lbapps.dev",
    public_queries=None,
    chats_today=None,
    chat_daily_limit: int = 0,
) -> APIRouter:
    router = APIRouter(prefix="/api")
    chat_slots = asyncio.Semaphore(4)
    storage = media_storage or MediaStorageAdapter(use_s3=False)

    @router.get("/media/{filename}")
    async def local_media(filename: str):
        import re

        from fastapi.responses import FileResponse

        if storage.use_s3 or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]*\.(png|jpg|jpeg|webp|mp4|webm)", filename
        ):
            raise HTTPException(404, "Media not found")
        path = (storage.local_upload_dir / filename).resolve()
        if not path.is_relative_to(storage.local_upload_dir.resolve()) or not path.is_file():
            raise HTTPException(404, "Media not found")
        return FileResponse(path)

    @router.get("/admin/monitoring")
    async def get_monitoring_config(request: Request):
        await require_admin_session(request)
        url = getattr(request.app.state, "grafana_public_url", grafana_public_url)
        return {
            "grafana_url": url,
            "media_storage_mode": storage.storage_mode,
        }

    @router.get("/admin/observability")
    async def get_observability_config(request: Request):
        await require_admin_session(request)
        # The Langfuse project page; the region's start page until LANGFUSE_PROJECT_URL is set.
        return {"langfuse_url": getattr(request.app.state, "langfuse_url", "")}

    @router.get("/projects")
    async def projects(
        request: Request, status: str | None = "published", include_archived: bool = False
    ):
        if status != "published" or include_archived:
            await require_admin_session(request)
            admin = True
        else:
            admin = await has_admin_session(request)

        if public_queries and not admin:
            return Response(await public_queries.projects(), media_type="application/json")
        items = await list_projects.execute(status=status, include_archived=include_archived)
        views = [storage.resolve_project_dict(project.to_dict()) for project in items]
        return views if admin else [public_project(view) for view in views]

    @router.post("/projects/order")
    async def reorder_project_endpoint(request: Request, body: ProjectOrderRequest):
        from app.adapters.inbound.http.admin_session import require_admin_session

        await require_admin_session(request)
        use_case = reorder_projects or ReorderProjects(list_projects.repository)
        try:
            items = await use_case.execute(body.project_type, body.project_ids)
            return [storage.resolve_project_dict(project.to_dict()) for project in items]
        except InvalidProjectOrder as exc:
            raise HTTPException(
                409, detail={"code": "order_conflict", "message": str(exc)}
            ) from exc

    @router.get("/projects/{project_id}")
    async def project(request: Request, project_id: str):
        try:
            # The admin editor loads and saves the full record, so a signed-in admin
            # must receive evidence and limitations or the next save would erase them.
            admin = await has_admin_session(request)
            if public_queries and not admin:
                try:
                    return Response(await public_queries.project(project_id), media_type="application/json")
                except ProjectNotFound:
                    pass
            item = await get_project.execute(project_id)
            if item.status != "published" and not admin:
                await require_admin_session(request)
            view = storage.resolve_project_dict(item.to_dict())
            return view if admin else public_project(view)
        except ProjectNotFound as exc:
            raise HTTPException(
                404, detail={"code": "project_not_found", "message": "Project not found."}
            ) from exc

    @router.put("/projects/{project_id}")
    async def save_project_endpoint(request: Request, project_id: str, body: ProjectSaveRequest):
        await require_admin_session(request)
        try:
            existing = await get_project.execute(project_id)
        except ProjectNotFound:
            existing = None
        if existing and body.revision != existing.revision:
            raise HTTPException(409, "Project changed or ID already exists. Reload before saving.")
        if not existing and body.revision != 0:
            raise HTTPException(409, "Project no longer exists.")
        if project_id != body.id:
            raise HTTPException(400, detail={"code": "id_mismatch", "message": "ID mismatch."})
        import json

        data = body.model_dump()
        previous = json.loads(json.dumps(existing.to_dict())) if existing else None
        changes = {}
        if previous is None or body.body_html != previous.get("body_html"):
            changes = (
                {"body_html": body.body_html or ""}
                if body.body_html is not None
                else {"sections": data["sections"]}
            )
        elif data["sections"] != previous["sections"]:
            changes = {"sections": data["sections"]}
        if previous is None or body.thumbnail != previous["thumbnail"]:
            changes["thumbnail"] = body.thumbnail
        normalized = normalize_project(data, changes)
        body_html = normalized["body_html"]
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
            sections=tuple(
                Section(item["heading"], tuple(item.get("paragraphs", [])))
                for item in normalized["sections"]
            ),
            evidence=tuple(Evidence(**item) for item in normalized["evidence"]),
            limitations=tuple(body.limitations),
            status=body.status,
            body_html=body_html,
            archive=body.archive,
            revision=body.revision,
        )
        try:
            saved = await save_project.execute(project_entity)
        except InvalidProjectOrder as exc:
            raise HTTPException(409, str(exc)) from exc
        return storage.resolve_project_dict(saved.to_dict())

    @router.post("/upload")
    @router.post("/admin/media/upload")
    async def upload_file(request: Request, file: UploadFile = File(...)):
        await require_admin_session(request)
        content_type = file.content_type or ""
        if not (content_type.startswith("image/") or content_type.startswith("video/")):
            raise HTTPException(400, "File must be an image or video")
        ext = file.filename.split(".")[-1] if file.filename and "." in file.filename else "bin"
        filename = f"{uuid.uuid4().hex}.{ext}"
        try:
            import io

            from starlette.concurrency import run_in_threadpool

            raw = await file.read(20 * 1024 * 1024 + 1)
            if len(raw) > 20 * 1024 * 1024:
                raise HTTPException(413, "Media exceeds 20 MB")
            if content_type.startswith("image/"):
                from app.adapters.inbound.http.admin_agent_routes import image_attachment

                try:
                    verified = image_attachment(raw, file.filename or "image")
                except Exception as exc:
                    raise HTTPException(422, "Use a valid PNG/JPEG/WebP image") from exc
                filename = verified["storage_filename"]
                content_type = verified["mime_type"]
            return await run_in_threadpool(
                storage.store_media, filename, content_type, io.BytesIO(raw)
            )
        except RuntimeError as exc:
            raise HTTPException(
                503, detail={"code": "s3_not_configured", "message": str(exc)}
            ) from exc

    @router.post("/chat")
    async def chat(body: ChatRequest, request: Request, background_tasks: BackgroundTasks):
        def record(answer_text, status):
            background_tasks.add_task(capture_chat, request, question=body.question, answer=answer_text,
                                      status=status, source=body.source, project_id=body.project_id)
        if body.project_id:
            try:
                if public_queries:
                    await public_queries.project(body.project_id)
                else:
                    await get_project.execute(body.project_id)
            except ProjectNotFound as exc:
                raise HTTPException(
                    404, detail={"code": "project_not_found", "message": "Project not found."}
                ) from exc
        # One budget for the whole site: every answer costs a paid model call.
        if chats_today and chat_daily_limit and not await has_admin_session(request):
            try:
                used = await chats_today()
            except Exception:  # the limit must not take the chat down with the database
                used = 0
            if used >= chat_daily_limit:
                raise HTTPException(
                    429,
                    detail={
                        "code": "daily_limit",
                        "message": "The assistant has answered its questions for today. Please try again tomorrow.",
                    },
                )
        try:
            await asyncio.wait_for(chat_slots.acquire(), timeout=0.1)
        except TimeoutError as exc:
            raise HTTPException(
                429,
                detail={
                    "code": "busy",
                    "message": "The assistant is answering other questions right now. Try again shortly.",
                },
            ) from exc
        try:
            session = chat_session.set(body.session_id)
            try:
                async with asyncio.timeout(80):
                    result = asdict(await answer.execute(body.question, body.project_id))
            finally:
                chat_session.reset(session)
            record(result["answer"], result["status"])
            return result
        except ChatFailure as exc:
            if exc.code == "timeout":
                status = 504
            elif exc.code in {
                "missing_api_key", "quota_exceeded", "tool_unavailable", "provider_unavailable",
                "model_unavailable", "provider_error", "provider_timeout", "provider_unreachable",
            }:
                status = 503
            else:
                status = 502
            record(str(exc), "error")
            return JSONResponse(status_code=status, background=background_tasks, content={"detail": {
                "code": exc.code, "message": str(exc), "request_id": exc.request_id,
                "trace": [asdict(event) for event in exc.trace],
            }})
        except TimeoutError:
            message = "The request took too long. Please try again."
            record(message, "error")
            return JSONResponse(status_code=504, background=background_tasks,
                                content={"detail": {"code": "timeout", "message": message}})
        finally:
            chat_slots.release()

    return router
