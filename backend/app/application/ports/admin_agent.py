from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class AdminAgentToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class AdminAgentStep:
    step: int
    thought: str
    tool_call: AdminAgentToolCall | None
    tool_result: dict[str, Any] | None
    duration_ms: int
    error_message: str | None = None


@dataclass(frozen=True)
class AdminAgentResult:
    trace_id: str
    answer: str
    iterations: list[AdminAgentStep]
    total_latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    status: str  # "success" | "error"
    draft_preview: dict[str, Any] | None = None


@dataclass(frozen=True)
class AdminAgentModelTurn:
    thought: str
    calls: tuple[AdminAgentToolCall, ...]
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw_state: Any = field(default=None, repr=False)
    # Prompt tokens served from the provider's prompt cache (a subset of prompt_tokens).
    cached_tokens: int = 0


class AdminAlertPort(Protocol):
    async def send_alert(self, subject: str, message: str) -> dict[str, Any]:
        """Dispatch operational alert via AWS SNS or local mock."""
        ...


class AdminMediaStoragePort(Protocol):
    async def upload_from_url(self, source_url: str, filename: str) -> dict[str, Any]:
        """Fetch remote media, store to S3/local storage, and return edge URL."""
        ...


class AdminAgentModelPort(Protocol):
    async def react_step(
        self,
        user_command: str,
        history: list[dict[str, Any]],
        available_tools: list[dict[str, Any]],
        role: str | None = None,
    ) -> AdminAgentModelTurn:
        """Execute one reasoning turn and return calls or a final answer.

        role=None is the orchestrator; a role name selects that sub-agent's instructions.
        """
        ...


class AgentMetricsPort(Protocol):
    def record_command(self, status: str) -> None:
        """Record command completion with 'success' or 'failure'."""
        ...

    def record_tool_call(self, tool_name: str, status: str) -> None:
        """Record tool call execution."""
        ...

    def record_tokens(self, prompt_tokens: int, completion_tokens: int, cached_tokens: int = 0) -> None:
        """Record token consumption; cached_tokens is the cached share of prompt_tokens."""
        ...

    def record_latency(self, seconds: float, status: str) -> None:
        """Record end-to-end latency histogram observation."""
        ...
