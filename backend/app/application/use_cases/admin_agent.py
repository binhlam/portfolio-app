from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable, Coroutine
from uuid import uuid4

from app.application.ports.admin_agent import (
    AdminAgentModelPort,
    AdminAgentResult,
    AdminAgentStep,
    AgentMetricsPort,
)
from app.application.ports.document_parser import ParsedDocument

logger = logging.getLogger("admin.agent")


class AdminAgentExecutionError(Exception):
    def __init__(self, message: str, trace_id: str, steps: list[AdminAgentStep] | None = None):
        super().__init__(message)
        self.trace_id = trace_id
        self.steps = steps or []


class AdminAgentUseCase:
    """Orchestrates autonomous multi-turn ReAct reasoning, FastMCP tool execution,

    OpenTelemetry GenAI structured JSON logging, and metric recording.
    """

    def __init__(
        self,
        model: AdminAgentModelPort,
        tool_runner: Callable[[str, dict[str, Any]], Coroutine[Any, Any, dict[str, Any]]],
        available_tools: list[dict[str, Any]],
        metrics: AgentMetricsPort | None = None,
        max_iterations: int = 5,
    ) -> None:
        self.model = model
        self.tool_runner = tool_runner
        self.available_tools = available_tools
        self.metrics = metrics
        self.max_iterations = max_iterations

    async def execute(
        self,
        user_command: str,
        user_email: str = "admin@portfolio",
        attached_document: ParsedDocument | None = None,
    ) -> AdminAgentResult:
        trace_id = f"agent-trace-{uuid4().hex[:8]}"
        start_time = time.perf_counter()
        iterations: list[AdminAgentStep] = []
        history: list[dict[str, Any]] = []

        total_prompt_tokens = 0
        total_completion_tokens = 0
        final_answer = ""
        current_step_num = 0
        draft_preview: dict[str, Any] | None = None

        effective_command = user_command
        if attached_document is not None and getattr(attached_document, "text_content", None):
            effective_command = (
                f"{user_command}\n\n"
                f"--- Attached Document: {attached_document.filename} ({getattr(attached_document, 'mime_type', 'unknown')}) ---\n"
                f"{attached_document.text_content}\n"
                f"--- End of Attached Document ---\n"
                f"Instructions: Analyze this attached document and execute the requested administrative action. "
                f"If drafting or updating a portfolio project based on this content, strictly structure the post with: "
                f"Title, Category ('Academic project' or 'Professional project'), 1-2 sentence Summary, Technologies list, "
                f"and structured sections: 'What I worked on', 'Project challenges', 'How I addressed them' (with diagram placeholder or embedded CDN image), "
                f"and 'What we produced' (summary table). Reflect limitations and context accurately."
            )

        try:
            for iteration in range(1, self.max_iterations + 1):
                turn = await self.model.react_step(effective_command, history, self.available_tools)
                total_prompt_tokens += turn.prompt_tokens
                total_completion_tokens += turn.completion_tokens

                if not turn.calls:
                    # Final synthesis reached
                    final_answer = turn.text or turn.thought or "Execution completed successfully."
                    break

                history.append(
                    {
                        "role": "model",
                        "thought": turn.thought,
                        "calls": [
                            {"id": c.id, "name": c.name, "arguments": c.arguments}
                            for c in turn.calls
                        ],
                        "raw_state": turn.raw_state,
                    }
                )

                for call in turn.calls:
                    current_step_num += 1
                    t0 = time.perf_counter()
                    try:
                        tool_result = await self.tool_runner(call.name, call.arguments)
                        dur_ms = int((time.perf_counter() - t0) * 1000)
                        step = AdminAgentStep(
                            step=current_step_num,
                            thought=turn.thought or f"Executing tool {call.name}",
                            tool_call=call,
                            tool_result=tool_result,
                            duration_ms=dur_ms,
                        )
                        iterations.append(step)
                        if self.metrics:
                            self.metrics.record_tool_call(call.name, "success")
                        if isinstance(tool_result, dict) and (tool_result.get("is_draft") or tool_result.get("status") == "created"):
                            draft_preview = tool_result

                        history.append(
                            {
                                "role": "tool",
                                "name": call.name,
                                "call_id": call.id,
                                "result": tool_result,
                            }
                        )

                    except Exception as exc:
                        dur_ms = int((time.perf_counter() - t0) * 1000)
                        step = AdminAgentStep(
                            step=current_step_num,
                            thought=turn.thought or f"Attempting tool {call.name}",
                            tool_call=call,
                            tool_result=None,
                            duration_ms=dur_ms,
                            error_message=str(exc),
                        )
                        iterations.append(step)
                        if self.metrics:
                            self.metrics.record_tool_call(call.name, "failure")
                        raise

            if not final_answer and iterations:
                final_answer = "All administrative operations were successfully executed."

            total_latency_ms = int((time.perf_counter() - start_time) * 1000)

            # Emit OpenTelemetry GenAI structured JSON log
            self._emit_otel_log(
                trace_id=trace_id,
                user_email=user_email,
                user_command=user_command,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                iterations=iterations,
                total_latency_ms=total_latency_ms,
                status="success",
            )

            if self.metrics:
                self.metrics.record_command("success")
                self.metrics.record_tokens(total_prompt_tokens, total_completion_tokens)
                self.metrics.record_latency(total_latency_ms / 1000.0, "success")

            return AdminAgentResult(
                trace_id=trace_id,
                answer=final_answer,
                iterations=iterations,
                total_latency_ms=total_latency_ms,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                status="success",
                draft_preview=draft_preview,
            )

        except Exception as exc:
            total_latency_ms = int((time.perf_counter() - start_time) * 1000)
            self._emit_otel_log(
                trace_id=trace_id,
                user_email=user_email,
                user_command=user_command,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                iterations=iterations,
                total_latency_ms=total_latency_ms,
                status="error",
                error_message=str(exc),
            )

            if self.metrics:
                self.metrics.record_command("failure")
                self.metrics.record_tokens(total_prompt_tokens, total_completion_tokens)
                self.metrics.record_latency(total_latency_ms / 1000.0, "failure")

            raise AdminAgentExecutionError(str(exc), trace_id=trace_id, steps=iterations) from exc

    def _emit_otel_log(
        self,
        trace_id: str,
        user_email: str,
        user_command: str,
        prompt_tokens: int,
        completion_tokens: int,
        iterations: list[AdminAgentStep],
        total_latency_ms: int,
        status: str,
        error_message: str | None = None,
    ) -> None:
        payload = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event": "admin_agent_execution",
            "trace_id": trace_id,
            "user_email": user_email,
            "raw_user_command": user_command,
            "gen_ai": {
                "system": "gemini",
                "request.model": "gemini-flash",
                "usage.prompt_tokens": prompt_tokens,
                "usage.completion_tokens": completion_tokens,
                "usage.total_tokens": prompt_tokens + completion_tokens,
            },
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
                for s in iterations
            ],
            "total_latency_ms": total_latency_ms,
            "status": status,
        }
        if error_message:
            payload["error"] = error_message

        line = json.dumps(payload)
        print(line, flush=True)
        logger.info(line)
