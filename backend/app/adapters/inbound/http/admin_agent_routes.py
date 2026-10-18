from __future__ import annotations

import logging
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.adapters.inbound.http.admin_session import COOKIE_NAME, require_admin_session
from app.application.ports.chat import ModelUnavailable
from app.application.use_cases.admin_agent import (
    AdminAgentExecutionError,
    AdminAgentUseCase,
)

logger = logging.getLogger("admin.agent.routes")


class AdminAgentChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


def create_admin_agent_router(admin_agent_use_case: AdminAgentUseCase) -> APIRouter:
    router = APIRouter(prefix="/api/admin/agent")

    @router.post("/chat")
    async def chat_with_agent(request: Request, body: AdminAgentChatRequest):
        # Enforce authenticated admin session
        await require_admin_session(request)

        # Retrieve user email from session
        token = request.cookies.get(COOKIE_NAME)
        identity = request.app.state.admin_sessions.get(token) if token else None
        user_email = identity[0] if identity else "admin@portfolio"

        try:
            result = await admin_agent_use_case.execute(
                user_command=body.command,
                user_email=user_email,
            )
            return {
                "trace_id": result.trace_id,
                "answer": result.answer,
                "status": result.status,
                "total_latency_ms": result.total_latency_ms,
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
        except AdminAgentExecutionError as exc:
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
        except ModelUnavailable as exc:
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
        except Exception as exc:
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

    return router
