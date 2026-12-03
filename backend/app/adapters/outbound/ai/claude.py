"""Claude (Anthropic Messages API) adapters for the visitor chat and the Admin Agent.

The application layer owns both agent loops; these adapters perform one model step each,
translate tool definitions and results to the Messages API shape, and map provider
errors to ModelUnavailable. Assistant content is replayed unchanged (including thinking
blocks), so the conversation history stays append-only. Each agent has its own ordered
model list: the visitor chain fails over in ResilientChat (one pinned model per entry),
the Admin Agent fails over inside ClaudeAdminAgentModel.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import anthropic
import httpx2

from app.adapters.outbound.ai.prompts import (
    ADMIN_ORCHESTRATOR_ADDENDUM,
    ADMIN_SUBAGENT_ROLES,
    ADMIN_SYSTEM_INSTRUCTION,
    VISITOR_SYSTEM_INSTRUCTION,
)
from app.adapters.outbound.observability.langfuse_observer import AgentObserver, claude_usage
from app.application.ports.admin_agent import AdminAgentModelTurn, AdminAgentToolCall
from app.application.ports.chat import (
    ModelTurn,
    ModelUnavailable,
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from app.application.use_cases.resilient_chat import RETRYABLE

logger = logging.getLogger("ai.claude")

FALLBACK_BETA = "server-side-fallback-2026-07-01"
NO_MORE_LOOKUPS = "No more lookups are available. Answer now from the results above and state what is missing."


def retry_delay(exc) -> float:
    """Seconds from a Retry-After header (number or HTTP date); 0 when absent or unusable."""
    value = getattr(getattr(exc, "response", None), "headers", {}).get("retry-after")
    if not value:
        return 0
    try:
        delay = float(value)
    except ValueError:
        try:
            delay = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return 0
    return max(0, delay) if 0 <= delay < float("inf") else 0


def supports_server_fallback(model: str) -> bool:
    """Claude Haiku has no server-side fallback, so the parameter is left out of its requests."""
    return not model.startswith("claude-haiku")


class ClaudeClient:
    """Shared async client: one request per agent step, with provider errors normalized."""

    def __init__(self, api_key: str, timeout_seconds: float, observer: AgentObserver | None = None):
        self.client = (
            # SDK retries are off: create() makes one bounded retry, so attempts never multiply.
            anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout_seconds, max_retries=0)
            if api_key
            else None
        )
        # Each request becomes one Langfuse generation (model, effort and usage; never prompt text).
        self.observer = observer or AgentObserver()

    @property
    def configured(self) -> bool:
        return self.client is not None

    async def close(self) -> None:
        # Several agent models share one client, so closing must be safe to repeat.
        client, self.client = self.client, None
        if client:
            await client.close()

    async def create(
        self,
        *,
        model: str,
        system: list[dict],
        messages: list[dict],
        tools: list[dict] | None = None,
        effort: str = "medium",
        tool_choice: dict | None = None,
        max_tokens: int = 16000,
        missing_key_message: str,
    ):
        if self.client is None:
            raise ModelUnavailable("missing_api_key", missing_key_message)
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "output_config": {"effort": effort},
            # Automatic caching of the growing loop history; the system breakpoint covers tools + system.
            "cache_control": {"type": "ephemeral"},
        }
        if supports_server_fallback(model):
            # Route a safety decline to the API's default fallback model instead of failing the turn.
            params["betas"] = [FALLBACK_BETA]
            params["fallbacks"] = "default"
        if tools:
            params["tools"] = tools
        if tool_choice:
            params["tool_choice"] = tool_choice
        for attempt in range(2):
            try:
                return await self._request(params)
            except ModelUnavailable as exc:
                # One quick retry of a transient failure on the same model. A long Retry-After
                # goes back to the caller, which fails over instead of holding a chat slot.
                if attempt == 0 and exc.code == "provider_error" and exc.retry_after <= 1:
                    await asyncio.sleep(max(exc.retry_after, random.uniform(0.25, 0.75)))
                    continue
                raise

    async def _request(self, params: dict[str, Any]):
        model, effort = params["model"], params["output_config"]["effort"]
        with self.observer.generation(model, effort) as generation:
            try:
                # Streaming avoids HTTP timeouts on long article drafts; only the final message is used.
                async with self.client.beta.messages.stream(**params) as stream:
                    response = await stream.get_final_message()
            except anthropic.AuthenticationError as exc:
                raise ModelUnavailable("invalid_api_key", "Claude rejected the API key. Check ANTHROPIC_API_KEY.") from exc
            except anthropic.PermissionDeniedError as exc:
                raise ModelUnavailable("invalid_api_key", f"The API key cannot use {model}. Check the configured Claude models.") from exc
            except anthropic.NotFoundError as exc:
                raise ModelUnavailable("model_unavailable", f"The Claude model {model} is unavailable. Check the configured Claude models.") from exc
            except anthropic.RateLimitError as exc:
                raise ModelUnavailable(
                    "quota_exceeded", "Claude is rate limited right now. Try again shortly.",
                    retry_after=retry_delay(exc),
                ) from exc
            except anthropic.APITimeoutError as exc:
                raise ModelUnavailable("provider_timeout", "Claude did not respond in time. Try again.") from exc
            except anthropic.APIStatusError as exc:
                kind = error_type(exc)
                logger.warning(
                    "claude_request_failed model=%s status=%s type=%s request_id=%s",
                    model, exc.status_code, kind, exc.request_id,
                )
                if exc.status_code < 400:
                    # An error event inside an open stream carries the stream's 200 status;
                    # only its type says what happened.
                    if kind == "rate_limit_error":
                        raise ModelUnavailable(
                            "quota_exceeded", "Claude is rate limited right now. Try again shortly.",
                        ) from exc
                    rejected = kind in REQUEST_ERROR_TYPES
                else:
                    rejected = exc.status_code < 500 and exc.status_code != 408
                if rejected:
                    # A rejected request would be rejected by the next model too; do not fail over.
                    raise ModelUnavailable("invalid_request", "Claude could not accept this request.") from exc
                raise ModelUnavailable(
                    "provider_error", "Claude could not complete this request. Try again later.",
                    retry_after=retry_delay(exc),
                ) from exc
            except anthropic.APIConnectionError as exc:
                raise ModelUnavailable("provider_unreachable", "Claude could not be reached. Check the connection and try again.") from exc
            except httpx2.TimeoutException as exc:
                # The SDK wraps transport errors only while sending; one raised while the
                # stream body is read arrives here unwrapped.
                raise ModelUnavailable("provider_timeout", "Claude did not respond in time. Try again.") from exc
            except httpx2.TransportError as exc:
                raise ModelUnavailable("provider_unreachable", "Claude's response was interrupted. Try again.") from exc
            generation.update(usage_details=claude_usage(response))
            if response.stop_reason == "refusal":
                raise ModelUnavailable("refused", "Claude declined this request. Rephrase it and try again.")
            if response.stop_reason == "max_tokens":
                raise ModelUnavailable("truncated_response", "Claude's response was cut off. Split the request and try again.")
            return response


REQUEST_ERROR_TYPES = frozenset({
    "invalid_request_error", "authentication_error", "permission_error", "not_found_error",
    "request_too_large", "billing_error",
})


def error_type(exc: anthropic.APIStatusError) -> str:
    """The API's error type from the response body, e.g. overloaded_error."""
    body = exc.body if isinstance(exc.body, dict) else {}
    error = body.get("error")
    return str(error.get("type") or "") if isinstance(error, dict) else ""


UNFINISHED_BLOCKS = ("thinking", "redacted_thinking", "tool_use")


def settled(content: list) -> list:
    """The assistant turn as it is kept and sent back.

    After a fallback inside one response, the thinking and tool-call blocks written before the
    last `fallback` block were abandoned by the API: they are left out, no tool runs for them,
    and the `fallback` block stays in place. A response without a fallback is returned unchanged.
    """
    last = max((i for i, block in enumerate(content) if getattr(block, "type", "") == "fallback"), default=-1)
    if last < 0:
        return content
    return [block for i, block in enumerate(content) if i >= last or getattr(block, "type", "") not in UNFINISHED_BLOCKS]


def tool_param(name: str, description: str, schema: dict) -> dict:
    return {"name": name, "description": description, "input_schema": schema or {"type": "object", "properties": {}}}


def cached_system(*texts: str) -> list[dict]:
    """The stable instruction is cached; role-specific text follows the cache breakpoint."""
    blocks = [{"type": "text", "text": texts[0], "cache_control": {"type": "ephemeral"}}]
    blocks.extend({"type": "text", "text": text} for text in texts[1:] if text)
    return blocks


def tool_result_block(call_id: str, result: Any, is_error: bool) -> dict:
    return {
        "type": "tool_result",
        "tool_use_id": call_id,
        "content": json.dumps(result, ensure_ascii=False, default=str),
        "is_error": is_error,
    }


def text_of(content) -> str:
    return "\n".join(block.text for block in content if block.type == "text" and block.text).strip()


def tool_uses(content) -> list:
    return [block for block in content if block.type == "tool_use"]


def usage_of(response) -> tuple[int, int, int]:
    usage = response.usage
    cached = usage.cache_read_input_tokens or 0
    prompt = (usage.input_tokens or 0) + cached + (usage.cache_creation_input_tokens or 0)
    return prompt, usage.output_tokens or 0, cached


@dataclass
class ClaudeState:
    messages: list[dict]


class ClaudeLanguageModel:
    """Visitor chat on one pinned model: read-only evidence lookups, low effort unless configured."""

    MISSING_KEY = "Chat is not connected yet. Add ANTHROPIC_API_KEY to the repository-root .env and restart the backend."

    def __init__(self, client: ClaudeClient, model: str, effort: str | None = None):
        self.client, self.model, self.effort = client, model, effort or "low"

    async def close(self) -> None:
        await self.client.close()

    async def _step(self, messages: list[dict], tools: list[ToolDefinition], allow_tools: bool) -> ModelTurn:
        response = await self.client.create(
            model=self.model,
            system=cached_system(VISITOR_SYSTEM_INSTRUCTION),
            messages=messages,
            tools=[tool_param(t.name, t.description, t.input_schema) for t in tools],
            tool_choice=None if allow_tools else {"type": "none"},
            effort=self.effort,
            max_tokens=8000,
            missing_key_message=self.MISSING_KEY,
        )
        content = settled(response.content)
        history = [*messages, {"role": "assistant", "content": content}]
        calls = tuple(ToolCall(block.name, dict(block.input or {}), block.id) for block in tool_uses(content))
        prompt, completion, cached = usage_of(response)
        return ModelTurn(calls, ClaudeState(history), text_of(content), prompt, completion, cached)

    async def select_tool(self, question: str, project_id: str | None, tools: list[ToolDefinition]) -> ModelTurn:
        messages = [{
            "role": "user",
            "content": f"Selected project ID: {project_id or 'None'}\nVisitor question: {question}",
        }]
        return await self._step(messages, tools, allow_tools=True)

    async def continue_turn(
        self, turn: ModelTurn, results: list[ToolResult], tools: list[ToolDefinition], allow_tools: bool
    ) -> ModelTurn:
        state: ClaudeState = turn.state
        # All results of one step go back in a single user message, matched by call ID.
        content: list[dict] = [tool_result_block(r.call.id, r.result, r.is_error) for r in results]
        if not allow_tools:
            content.append({"type": "text", "text": NO_MORE_LOOKUPS})
        messages = [*state.messages, {"role": "user", "content": content}]
        return await self._step(messages, tools, allow_tools)


@dataclass(frozen=True)
class AdminClaudeState:
    """One assistant turn and the model that wrote it."""

    model: str
    content: list


class ClaudeAdminAgentModel:
    """Admin Agent orchestrator and sub-agents: one ReAct step per call, with model failover."""

    MISSING_KEY = "Admin Agent is not connected. Ensure ANTHROPIC_API_KEY is configured in the repository-root .env."
    # Used when the configured model carries no effort level of its own.
    ROLE_EFFORT = {None: "medium", "researcher": "low", "content_editor": "medium"}

    def __init__(self, client: ClaudeClient, models: list[tuple[str, str | None]]):
        self.client = client
        self.efforts: dict[str, str | None] = {}
        for name, effort in models:
            self.efforts.setdefault(name, effort)
        self.models = list(self.efforts)

    async def close(self) -> None:
        await self.client.close()

    def _messages(self, user_command: str, history: list[dict[str, Any]], model: str) -> list[dict]:
        # Earlier turns are sent back unchanged, also after a model switch: the API leaves out
        # the thinking blocks the current model cannot read, and an edited history is rejected.
        messages: list[dict] = [{"role": "user", "content": f"Administrator Command: {user_command}"}]
        pending_results: list[dict] = []
        for entry in history:
            if entry.get("role") == "model":
                if pending_results:
                    messages.append({"role": "user", "content": pending_results})
                    pending_results = []
                state = entry["raw_state"]
                content = state.content if isinstance(state, AdminClaudeState) else state
                messages.append({"role": "assistant", "content": content})
            elif entry.get("role") == "tool":
                pending_results.append(
                    tool_result_block(entry["call_id"], entry["result"], bool(entry.get("is_error")))
                )
        if pending_results:
            messages.append({"role": "user", "content": pending_results})
        return messages

    async def react_step(
        self,
        user_command: str,
        history: list[dict[str, Any]],
        available_tools: list[dict[str, Any]],
        role: str | None = None,
    ) -> AdminAgentModelTurn:
        if role is None:
            system = cached_system(ADMIN_SYSTEM_INSTRUCTION, ADMIN_ORCHESTRATOR_ADDENDUM)
        else:
            system = cached_system(ADMIN_SYSTEM_INSTRUCTION, ADMIN_SUBAGENT_ROLES[role])
        tools = [tool_param(t["name"], t["description"], t["parameters"]) for t in available_tools]
        # Stay on the model that answered the previous step of this request; then configured order.
        states = [e.get("raw_state") for e in history if e.get("role") == "model"]
        preferred = next(
            (s.model for s in reversed(states) if isinstance(s, AdminClaudeState) and s.model in self.efforts),
            self.models[0] if self.models else "",
        )
        order = [preferred, *(m for m in self.models if m != preferred)] if preferred else []
        if not order:
            raise ModelUnavailable("model_unavailable", "No Admin Agent model is configured.")
        last_error: ModelUnavailable | None = None
        for model in order:
            try:
                response = await self.client.create(
                    model=model,
                    system=system,
                    messages=self._messages(user_command, history, model),
                    tools=tools,
                    effort=self.efforts[model] or self.ROLE_EFFORT.get(role, "medium"),
                    max_tokens=64000,
                    missing_key_message=self.MISSING_KEY,
                )
                break
            except ModelUnavailable as exc:
                if exc.code not in RETRYABLE:
                    raise
                last_error = exc
                logger.warning("admin_model_attempt model=%s status=%s", model, exc.code)
        else:
            raise ModelUnavailable(
                last_error.code if last_error else "model_unavailable",
                "The configured admin models are temporarily unavailable. Please try again.",
            ) from last_error
        content = settled(response.content)
        calls = tuple(
            AdminAgentToolCall(block.id, block.name, dict(block.input or {}))
            for block in tool_uses(content)
        )
        prompt, completion, cached = usage_of(response)
        return AdminAgentModelTurn(
            thought="",
            calls=calls,
            text=text_of(content),
            prompt_tokens=prompt,
            completion_tokens=completion,
            raw_state=AdminClaudeState(model, content),
            cached_tokens=cached,
        )
