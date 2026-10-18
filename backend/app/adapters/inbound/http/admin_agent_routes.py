from __future__ import annotations

import logging
from dataclasses import replace
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.adapters.inbound.http.admin_session import COOKIE_NAME, require_admin_session
from app.application.ports.chat import ModelUnavailable
from app.application.ports.document_parser import DocumentParserPort
from app.application.use_cases.admin_agent import (
    AdminAgentExecutionError,
    AdminAgentUseCase,
)
from app.application.use_cases.projects import GetProject, SaveProject

logger = logging.getLogger("admin.agent.routes")


class AdminAgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ApproveDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def create_admin_agent_router(
    admin_agent_use_case: AdminAgentUseCase,
    document_parser: DocumentParserPort | None = None,
    get_project: GetProject | None = None,
    save_project: SaveProject | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/admin/agent")

    def _format_result(result):
        return {
            "trace_id": result.trace_id,
            "answer": result.answer,
            "status": result.status,
            "total_latency_ms": result.total_latency_ms,
            "draft_preview": result.draft_preview,
            "iterations": [
                {
                    "step": s.step,
                    "thought": s.thought,
                    "tool_call": {
                        "id": s.tool_call.id,
                        "name": s.tool_call.name,
                        "arguments": s.tool_call.arguments,
                    }
                    if s.tool_call
                    else None,
                    "tool_result": s.tool_result,
                    "duration_ms": s.duration_ms,
                    "error_message": s.error_message,
                }
                for s in result.iterations
            ],
        }

    def _handle_error(exc: Exception):
        if isinstance(exc, AdminAgentExecutionError):
            logger.warning("Admin Agent execution failed [%s]: %s", exc.trace_id, exc)
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "agent_execution_error",
                    "message": str(exc),
                    "trace_id": exc.trace_id,
                    "steps": [
                        {
                            "step": s.step,
                            "thought": s.thought,
                            "tool_name": s.tool_call.name if s.tool_call else None,
                            "error_message": s.error_message,
                        }
                        for s in exc.steps
                    ],
                },
            ) from exc
        elif isinstance(exc, ModelUnavailable):
            trace_id = f"agent-trace-{uuid4().hex[:8]}"
            logger.error("Admin Agent LLM unavailable [%s]: %s", trace_id, exc)
            status_code = 503 if exc.code in {"missing_api_key", "quota_exceeded"} else 502
            raise HTTPException(
                status_code=status_code,
                detail={
                    "code": exc.code,
                    "message": str(exc),
                    "trace_id": trace_id,
                },
            ) from exc
        else:
            trace_id = f"agent-trace-{uuid4().hex[:8]}"
            logger.error("Unexpected Admin Agent failure [%s]: %s", trace_id, exc, exc_info=True)
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "internal_agent_error",
                    "message": f"Unexpected error: {exc}",
                    "trace_id": trace_id,
                },
            ) from exc

    @router.post("/chat")
    async def chat_with_agent(request: Request, body: AdminAgentChatRequest):
        await require_admin_session(request)
        token = request.cookies.get(COOKIE_NAME)
        identity = request.app.state.admin_sessions.get(token) if token else None
        user_email = identity[0] if identity else "admin@portfolio"

        try:
            result = await admin_agent_use_case.execute(
                user_command=body.command,
                user_email=user_email,
            )
            return _format_result(result)
        except Exception as exc:
            _handle_error(exc)

    @router.post("/chat-upload")
    async def chat_with_agent_and_document(
        request: Request,
        command: Annotated[str, Form(...)],
        file: UploadFile | None = File(None),
    ):
        await require_admin_session(request)
        token = request.cookies.get(COOKIE_NAME)
        identity = request.app.state.admin_sessions.get(token) if token else None
        user_email = identity[0] if identity else "admin@portfolio"

        attached_doc = None
        if file is not None and document_parser is not None:
            file_bytes = await file.read()
            attached_doc = await document_parser.parse_document(
                file_bytes=file_bytes,
                filename=file.filename or "document",
                mime_type=file.content_type,
            )

        try:
            result = await admin_agent_use_case.execute(
                user_command=command,
                user_email=user_email,
                attached_document=attached_doc,
            )
            return _format_result(result)
        except Exception as exc:
            _handle_error(exc)

    @router.post("/approve-draft")
    async def approve_draft_project(request: Request, body: ApproveDraftRequest):
        await require_admin_session(request)
        if get_project is None or save_project is None:
            raise HTTPException(500, "Project operations are not configured")

        try:
            project = await get_project.execute(body.project_id)
        except Exception as exc:
            raise HTTPException(404, f"Project '{body.project_id}' not found") from exc

        published = replace(project, status="published", archive=False)
        saved = await save_project.execute(published)
        logger.info("Admin approved and published project draft: %s", saved.id)
        return {
            "status": "published",
            "project_id": saved.id,
            "title": saved.title,
            "project_type": saved.project_type,
        }

    return router
