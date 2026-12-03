"""Fixture-based checks of the Claude adapters' request shapes. No network call is made."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.adapters.outbound.ai.claude import (
    NO_MORE_LOOKUPS,
    AdminClaudeState,
    ClaudeAdminAgentModel,
    ClaudeClient,
    ClaudeLanguageModel,
    settled,
)
from app.application.ports.chat import ModelUnavailable, ToolDefinition, ToolResult

USAGE = SimpleNamespace(input_tokens=5, output_tokens=7, cache_read_input_tokens=3, cache_creation_input_tokens=0)


def message(*content, stop_reason="end_turn"):
    return SimpleNamespace(content=list(content), stop_reason=stop_reason, usage=USAGE)


def text(value):
    return SimpleNamespace(type="text", text=value)


def tool_use(id, name, arguments):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=arguments)


def thinking():
    return SimpleNamespace(type="thinking", thinking="", signature="signed-by-primary")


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
    client = ClaudeClient("fixture-key", 30)
    fake = FakeMessages(responses)
    client.client = SimpleNamespace(beta=SimpleNamespace(messages=fake), close=None)
    return client, fake


TOOLS = [ToolDefinition("get_project", "Read", {"type": "object"})]


def busy():
    """A transient failure as the provider reports it: the adapter retries once, so it comes twice."""
    return [status_error(anthropic.InternalServerError, 503)] * 2


async def test_visitor_loop_returns_all_results_in_one_message_and_can_forbid_more_lookups():
    client, fake = client_with(
        message(tool_use("t1", "get_project", {"project_id": "a"}), tool_use("t2", "get_project", {"project_id": "b"}), stop_reason="tool_use"),
        message(text("Answer from both.")),
    )
    model = ClaudeLanguageModel(client, "claude-sonnet-5-5")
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
    assert request["model"] == "claude-sonnet-5-5" and request["output_config"] == {"effort": "low"}
    assert request["fallbacks"] == "default"
    assert request["cache_control"] == {"type": "ephemeral"}
    assert final.cached_tokens == 3


async def test_admin_history_groups_tool_results_and_selects_role_instructions():
    client, fake = client_with(message(text("done")))
    model = ClaudeAdminAgentModel(client, [("claude-sonnet-5-5", None)])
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
    assert result.text == "done"
    assert result.raw_state == AdminClaudeState("claude-sonnet-5-5", result.raw_state.content)
    assert result.raw_state.content[0].type == "text"


def status_error(cls, code, kind=None):
    response = httpx2.Response(code, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    body = {"type": "error", "error": {"type": kind, "message": "fixture"}} if kind else None
    return cls("fixture", response=response, body=body)


@pytest.mark.parametrize(("error", "code"), [
    (status_error(anthropic.RateLimitError, 429), "quota_exceeded"),
    (status_error(anthropic.AuthenticationError, 401), "invalid_api_key"),
    (status_error(anthropic.NotFoundError, 404), "model_unavailable"),
    (status_error(anthropic.InternalServerError, 500), "provider_error"),
    (status_error(anthropic.BadRequestError, 400), "invalid_request"),
    (anthropic.APITimeoutError(httpx2.Request("POST", "https://api.anthropic.com/v1/messages")), "provider_timeout"),
    # An error event inside an open stream has the stream's 200 status; its type decides.
    (status_error(anthropic.APIStatusError, 200, "overloaded_error"), "provider_error"),
    (status_error(anthropic.APIStatusError, 200, "api_error"), "provider_error"),
    (status_error(anthropic.APIStatusError, 200, "rate_limit_error"), "quota_exceeded"),
    (status_error(anthropic.APIStatusError, 200, "invalid_request_error"), "invalid_request"),
    # A transport failure while the stream body is read is not wrapped by the SDK.
    (httpx2.ReadTimeout("fixture"), "provider_timeout"),
    (httpx2.RemoteProtocolError("fixture"), "provider_unreachable"),
])
async def test_provider_errors_are_normalized(error, code, no_retry_pause):
    client, _ = client_with(error, error)
    with pytest.raises(ModelUnavailable) as captured:
        await ClaudeLanguageModel(client, "claude-sonnet-5-5").select_tool("q", None, TOOLS)
    assert captured.value.code == code


async def test_refusal_and_missing_key_are_reported_without_a_call():
    client, _ = client_with(message(stop_reason="refusal"))
    with pytest.raises(ModelUnavailable, match="declined"):
        await ClaudeLanguageModel(client, "claude-sonnet-5-5").select_tool("q", None, TOOLS)
    with pytest.raises(ModelUnavailable) as captured:
        await ClaudeLanguageModel(ClaudeClient("", 30), "claude-sonnet-5-5").select_tool("q", None, TOOLS)
    assert captured.value.code == "missing_api_key"


async def test_haiku_requests_leave_out_the_server_side_fallback():
    client, fake = client_with(message(text("Short answer.")))
    await ClaudeLanguageModel(client, "claude-haiku-5-5", "medium").select_tool("q", None, TOOLS)
    request = fake.requests[0]
    assert request["model"] == "claude-haiku-5-5" and request["output_config"] == {"effort": "medium"}
    assert "fallbacks" not in request and "betas" not in request


async def test_rate_limit_carries_the_retry_after_delay():
    response = httpx2.Response(
        429, headers={"retry-after": "12"},
        request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"),
    )
    client, _ = client_with(anthropic.RateLimitError("fixture", response=response, body=None))
    with pytest.raises(ModelUnavailable) as captured:
        await ClaudeLanguageModel(client, "claude-sonnet-5-5").select_tool("q", None, TOOLS)
    assert captured.value.retry_after == 12


def fallback_block():
    return SimpleNamespace(type="fallback")


async def test_blocks_abandoned_by_a_fallback_inside_one_response_are_not_run_or_replayed():
    client, fake = client_with(
        message(
            thinking(), tool_use("old", "get_project", {"project_id": "a"}), text("Kept text."),
            fallback_block(),
            tool_use("new", "get_project", {"project_id": "b"}),
            stop_reason="tool_use",
        ),
    )
    turn = await ClaudeAdminAgentModel(client, [("claude-sonnet-5-5", None)]).react_step("Read", [], [])
    assert [call.id for call in turn.calls] == ["new"]
    assert [block.type for block in turn.raw_state.content] == ["text", "fallback", "tool_use"]


def test_a_response_without_a_fallback_is_kept_unchanged():
    content = [thinking(), tool_use("c1", "get_project", {})]
    assert settled(content) is content

