"""Claude (Anthropic Messages API) adapters for the visitor chat and the Admin Agent.

The application layer owns both agent loops; these adapters perform one model step each,
translate tool definitions and results to the Messages API shape, and map provider
errors to ModelUnavailable. Assistant content is replayed unchanged (including thinking
blocks), so the conversation history stays append-only.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import anthropic

from app.adapters.outbound.ai.prompts import (
    ADMIN_ORCHESTRATOR_ADDENDUM,
    ADMIN_SUBAGENT_ROLES,
    ADMIN_SYSTEM_INSTRUCTION,
    VISITOR_SYSTEM_INSTRUCTION,
)
from app.application.ports.admin_agent import AdminAgentModelTurn, AdminAgentToolCall
from app.application.ports.chat import (
    ModelTurn,
    ModelUnavailable,
    ToolCall,
    ToolDefinition,
    ToolResult,
)

logger = logging.getLogger("ai.claude")

FALLBACK_BETA = "server-side-fallback-2026-07-01"
NO_MORE_LOOKUPS = "No more lookups are available. Answer now from the results above and state what is missing."


class ClaudeClient:
    """Shared async client: one request per agent step, with provider errors normalized."""

    def __init__(self, api_key: str, model: str, timeout_seconds: float):
        self.model = model
        self.client = (
            anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout_seconds, max_retries=2)
            if api_key
            else None
        )

    @property
    def configured(self) -> bool:
        return self.client is not None

    async def close(self) -> None:
        if self.client:
            await self.client.close()

    async def create(
        self,
        *,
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
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "output_config": {"effort": effort},
            # Automatic caching of the growing loop history; the system breakpoint covers tools + system.
            "cache_control": {"type": "ephemeral"},
            "betas": [FALLBACK_BETA],
            # Route a safety decline to the API's default fallback model instead of failing the turn.
            "fallbacks": "default",
        }
        if tools:
            params["tools"] = tools
        if tool_choice:
            params["tool_choice"] = tool_choice
        try:
            # Streaming avoids HTTP timeouts on long article drafts; only the final message is used.
            async with self.client.beta.messages.stream(**params) as stream:
                response = await stream.get_final_message()
        except anthropic.AuthenticationError as exc:
            raise ModelUnavailable("invalid_api_key", "Claude rejected the API key. Check ANTHROPIC_API_KEY.") from exc
        except anthropic.PermissionDeniedError as exc:
            raise ModelUnavailable("invalid_api_key", "The API key cannot use this Claude model. Check ANTHROPIC_MODEL.") from exc
        except anthropic.NotFoundError as exc:
            raise ModelUnavailable("model_unavailable", "The configured Claude model is unavailable. Check ANTHROPIC_MODEL.") from exc
        except anthropic.RateLimitError as exc:
            raise ModelUnavailable("quota_exceeded", "Claude is rate limited right now. Try again shortly.") from exc
        except anthropic.APITimeoutError as exc:
            raise ModelUnavailable("provider_unreachable", "Claude did not respond in time. Try again.") from exc
        except anthropic.APIStatusError as exc:
            logger.warning("claude_request_failed status=%s request_id=%s", exc.status_code, exc.request_id)
            raise ModelUnavailable("provider_error", "Claude could not complete this request. Try again later.") from exc
        except anthropic.APIConnectionError as exc:
            raise ModelUnavailable("provider_unreachable", "Claude could not be reached. Check the connection and try again.") from exc
        if response.stop_reason == "refusal":
            raise ModelUnavailable("refused", "Claude declined this request. Rephrase it and try again.")
        if response.stop_reason == "max_tokens":
            raise ModelUnavailable("response_truncated", "Claude's response was cut off. Split the request and try again.")
        return response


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
    """Visitor chat: read-only evidence lookups at low effort."""

    MISSING_KEY = "Chat is not connected yet. Add ANTHROPIC_API_KEY to the repository-root .env and restart the backend."

    def __init__(self, client: ClaudeClient, effort: str = "low"):
        self.client, self.effort = client, effort

    async def close(self) -> None:
        await self.client.close()

    async def _step(self, messages: list[dict], tools: list[ToolDefinition], allow_tools: bool) -> ModelTurn:
        response = await self.client.create(
            system=cached_system(VISITOR_SYSTEM_INSTRUCTION),
            messages=messages,
            tools=[tool_param(t.name, t.description, t.input_schema) for t in tools],
            tool_choice=None if allow_tools else {"type": "none"},
            effort=self.effort,
            max_tokens=8000,
            missing_key_message=self.MISSING_KEY,
        )
        history = [*messages, {"role": "assistant", "content": response.content}]
        calls = tuple(ToolCall(block.name, dict(block.input or {}), block.id) for block in tool_uses(response.content))
        prompt, completion, cached = usage_of(response)
        return ModelTurn(calls, ClaudeState(history), text_of(response.content), prompt, completion, cached)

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


class ClaudeAdminAgentModel:
    """Admin Agent orchestrator and sub-agents: one ReAct step per call."""

    MISSING_KEY = "Admin Agent is not connected. Ensure ANTHROPIC_API_KEY is configured in the repository-root .env."
    ROLE_EFFORT = {None: "medium", "researcher": "low", "content_editor": "medium"}

    def __init__(self, client: ClaudeClient):
        self.client = client

    async def close(self) -> None:
        await self.client.close()

    async def react_step(
        self,
        user_command: str,
        history: list[dict[str, Any]],
        available_tools: list[dict[str, Any]],
        role: str | None = None,
    ) -> AdminAgentModelTurn:
        messages: list[dict] = [{"role": "user", "content": f"Administrator Command: {user_command}"}]
        pending_results: list[dict] = []
        for entry in history:
            if entry.get("role") == "model":
                if pending_results:
                    messages.append({"role": "user", "content": pending_results})
                    pending_results = []
                messages.append({"role": "assistant", "content": entry["raw_state"]})
            elif entry.get("role") == "tool":
                pending_results.append(
                    tool_result_block(entry["call_id"], entry["result"], bool(entry.get("is_error")))
                )
        if pending_results:
            messages.append({"role": "user", "content": pending_results})

        if role is None:
            system = cached_system(ADMIN_SYSTEM_INSTRUCTION, ADMIN_ORCHESTRATOR_ADDENDUM)
        else:
            system = cached_system(ADMIN_SYSTEM_INSTRUCTION, ADMIN_SUBAGENT_ROLES[role])
        response = await self.client.create(
            system=system,
            messages=messages,
            tools=[tool_param(t["name"], t["description"], t["parameters"]) for t in available_tools],
            effort=self.ROLE_EFFORT.get(role, "medium"),
            max_tokens=64000,
            missing_key_message=self.MISSING_KEY,
        )
        calls = tuple(
            AdminAgentToolCall(block.id, block.name, dict(block.input or {}))
            for block in tool_uses(response.content)
        )
        prompt, completion, cached = usage_of(response)
        return AdminAgentModelTurn(
            thought="",
            calls=calls,
            text=text_of(response.content),
            prompt_tokens=prompt,
            completion_tokens=completion,
            raw_state=response.content,
            cached_tokens=cached,
        )
