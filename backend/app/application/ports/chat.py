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


@dataclass(frozen=True)
class ModelTurn:
    calls: tuple[ToolCall, ...]
    # Opaque provider state preserves signed model parts without coupling inner layers to an SDK.
    state: Any = field(default=None, repr=False)


class ToolGateway(Protocol):
    async def discover(self) -> list[ToolDefinition]: ...

    async def call(self, name: str, arguments: dict) -> dict | list: ...


class LanguageModel(Protocol):
    async def select_tool(
        self, question: str, project_id: str | None, tools: list[ToolDefinition]
    ) -> ModelTurn: ...

    async def answer(self, turn: ModelTurn, call: ToolCall, result: dict | list) -> str: ...


class ModelUnavailable(Exception):
    def __init__(self, code: str, message: str, *, retry_after: float = 0):
        self.code = code
        self.retry_after = retry_after
        super().__init__(message)


class ToolUnavailable(Exception):
    pass

