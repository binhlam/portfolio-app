"""Fixture-based checks of the Claude adapters' request shapes. No network call is made."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.adapters.outbound.ai.claude import (
    NO_MORE_LOOKUPS,
    ClaudeAdminAgentModel,
    ClaudeClient,
    ClaudeLanguageModel,
)
from app.application.ports.chat import ModelUnavailable, ToolDefinition, ToolResult

USAGE = SimpleNamespace(input_tokens=5, output_tokens=7, cache_read_input_tokens=3, cache_creation_input_tokens=0)


def message(*content, stop_reason="end_turn"):
    return SimpleNamespace(content=list(content), stop_reason=stop_reason, usage=USAGE)


def text(value):
    return SimpleNamespace(type="text", text=value)


def tool_use(id, name, arguments):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=arguments)


class FakeMessages:
    def __init__(self, responses):
        self.responses, self.requests = list(responses), []

    @asynccontextmanager
    async def stream(self, **params):
        self.requests.append(params)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        yield SimpleNamespace(get_final_message=self._final(response))

    @staticmethod
    def _final(response):
        async def final():
            return response
        return final


def client_with(*responses):
    client = ClaudeClient("fixture-key", "claude-opus-5-5", 30)
    fake = FakeMessages(responses)
    client.client = SimpleNamespace(beta=SimpleNamespace(messages=fake), close=None)
    return client, fake


TOOLS = [ToolDefinition("get_project", "Read", {"type": "object"})]


async def test_visitor_loop_returns_all_results_in_one_message_and_can_forbid_more_lookups():
    client, fake = client_with(
        message(tool_use("t1", "get_project", {"project_id": "a"}), tool_use("t2", "get_project", {"project_id": "b"}), stop_reason="tool_use"),
        message(text("Answer from both.")),
    )
    model = ClaudeLanguageModel(client)
    turn = await model.select_tool("Compare a and b", None, TOOLS)
    assert [c.id for c in turn.calls] == ["t1", "t2"]
    assert turn.prompt_tokens == 8 and turn.completion_tokens == 7
    final = await model.continue_turn(
        turn, [ToolResult(turn.calls[0], {"id": "a"}), ToolResult(turn.calls[1], {"error": "missing"}, True)], TOOLS, allow_tools=False
    )
    assert final.text == "Answer from both." and final.calls == ()
    request = fake.requests[1]
    assert request["tool_choice"] == {"type": "none"}
    results = request["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results[:2]] == ["t1", "t2"] and results[1]["is_error"] is True
    assert results[-1] == {"type": "text", "text": NO_MORE_LOOKUPS}
    # Assistant content is replayed unchanged so the history stays append-only.
    assert request["messages"][1]["role"] == "assistant"
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert request["fallbacks"] == "default"
    assert request["cache_control"] == {"type": "ephemeral"}
    assert final.cached_tokens == 3


async def test_admin_history_groups_tool_results_and_selects_role_instructions():
    client, fake = client_with(message(text("done")))
    model = ClaudeAdminAgentModel(client)
    raw = [tool_use("a", "get_project", {}), tool_use("b", "get_project", {})]
    history = [
        {"role": "model", "calls": [], "raw_state": raw},
        {"role": "tool", "name": "get_project", "call_id": "a", "result": {"id": "x"}},
        {"role": "tool", "name": "get_project", "call_id": "b", "result": {"error": "no"}, "is_error": True},
    ]
    tools = [{"name": "get_project", "description": "Read", "parameters": {"type": "object"}}]
    result = await model.react_step("command", history, tools, role="researcher")
    request = fake.requests[0]
    assert [m["role"] for m in request["messages"]] == ["user", "assistant", "user"]
    assert request["messages"][1]["content"] is raw
    assert [b["tool_use_id"] for b in request["messages"][2]["content"]] == ["a", "b"]
    assert "researcher sub-agent" in request["system"][1]["text"]
    assert request["output_config"] == {"effort": "low"}
    assert result.text == "done" and result.raw_state[0].type == "text"


def status_error(cls, code):
    response = httpx2.Response(code, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    return cls("fixture", response=response, body=None)


@pytest.mark.parametrize(("error", "code"), [
    (status_error(anthropic.RateLimitError, 429), "quota_exceeded"),
    (status_error(anthropic.AuthenticationError, 401), "invalid_api_key"),
    (status_error(anthropic.NotFoundError, 404), "model_unavailable"),
    (status_error(anthropic.InternalServerError, 500), "provider_error"),
])
async def test_provider_errors_are_normalized(error, code):
    client, _ = client_with(error)
    with pytest.raises(ModelUnavailable) as captured:
        await ClaudeLanguageModel(client).select_tool("q", None, TOOLS)
    assert captured.value.code == code


async def test_refusal_and_missing_key_are_reported_without_a_call():
    client, _ = client_with(message(stop_reason="refusal"))
    with pytest.raises(ModelUnavailable, match="declined"):
        await ClaudeLanguageModel(client).select_tool("q", None, TOOLS)
    with pytest.raises(ModelUnavailable) as captured:
        await ClaudeLanguageModel(ClaudeClient("", "claude-opus-5-5", 30)).select_tool("q", None, TOOLS)
    assert captured.value.code == "missing_api_key"
