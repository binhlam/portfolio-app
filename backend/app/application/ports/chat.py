from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict
    # Provider call ID; the host echoes it so each result is matched to its call.
    id: str = ""


@dataclass(frozen=True)
class ToolResult:
    call: ToolCall
    result: Any
    is_error: bool = False


@dataclass(frozen=True)
class ModelTurn:
    calls: tuple[ToolCall, ...]
    # Opaque provider state preserves signed model content without coupling inner layers to an SDK.
    state: Any = field(default=None, repr=False)
    text: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # Prompt tokens served from the provider's prompt cache (a subset of prompt_tokens).
    cached_tokens: int = 0


class ToolGateway(Protocol):
    async def discover(self) -> list[ToolDefinition]: ...

    async def call(self, name: str, arguments: dict) -> dict | list: ...


class LanguageModel(Protocol):
    async def select_tool(
        self, question: str, project_id: str | None, tools: list[ToolDefinition]
    ) -> ModelTurn:
        """First agent-loop step: the model either requests lookups or answers directly."""
        ...

    async def continue_turn(
        self,
        turn: ModelTurn,
        results: list[ToolResult],
        tools: list[ToolDefinition],
        allow_tools: bool,
    ) -> ModelTurn:
        """Feed every result of the previous step back; with allow_tools=False the model must answer."""
        ...


class ModelUnavailable(Exception):
    def __init__(self, code: str, message: str, *, retry_after: float = 0):
        self.code = code
        self.retry_after = retry_after
        super().__init__(message)


class ToolUnavailable(Exception):
    pass
