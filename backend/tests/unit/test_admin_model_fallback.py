"""Admin Agent model failover on Claude. Fixture-based; no network call is made."""

import anthropic
import pytest

from app.adapters.outbound.ai.claude import ClaudeAdminAgentModel
from app.application.ports.chat import ModelUnavailable
from tests.unit.test_claude_adapter import (
    busy,
    client_with,
    message,
    status_error,
    text,
    thinking,
    tool_use,
)

MODELS = [("claude-sonnet-5-5", None), ("claude-sonnet-5", None)]


async def test_admin_fallback_sends_the_history_unchanged_to_the_standby(no_retry_pause):
    client, fake = client_with(
        message(thinking(), tool_use("c1", "get_project", {"project_id": "p"}), stop_reason="tool_use"),
        *busy(),
        message(text("The candidate is ready for review.")),
        message(text("Still ready.")),
    )
    model = ClaudeAdminAgentModel(client, MODELS)
    first = await model.react_step("Read p", [], [])
    history = [
        {"role": "model", "calls": [{"id": "c1", "name": "get_project", "arguments": {"project_id": "p"}}],
         "raw_state": first.raw_state},
        {"role": "tool", "name": "get_project", "call_id": "c1", "result": {"title": "Current candidate"}},
    ]
    second = await model.react_step("Read p", history, [])
    assert second.raw_state.model == "claude-sonnet-5"
    # The primary model receives its own turn unchanged, thinking block included.
    primary_retry = fake.requests[1]
    assert primary_retry["model"] == "claude-sonnet-5-5"
    assert [b.type for b in primary_retry["messages"][1]["content"]] == ["thinking", "tool_use"]
    # The standby receives the same turn: the API itself leaves out a thinking block it cannot read.
    assert fake.requests[2]["model"] == "claude-sonnet-5-5"  # One quick retry, then failover.
    standby = fake.requests[3]
    assert standby["model"] == "claude-sonnet-5"
    assert [b.type for b in standby["messages"][1]["content"]] == ["thinking", "tool_use"]
    assert "Current candidate" in standby["messages"][2]["content"][0]["content"]
    history.append({"role": "model", "raw_state": second.raw_state, "text": second.text})
    await model.react_step("Read p", history, [])
    assert fake.requests[4]["model"] == "claude-sonnet-5"  # Sticky within this request.


async def test_admin_invalid_request_does_not_switch_models():
    client, fake = client_with(status_error(anthropic.BadRequestError, 400))
    with pytest.raises(ModelUnavailable) as caught:
        await ClaudeAdminAgentModel(client, MODELS).react_step("Prepare", [], [])
    assert caught.value.code == "invalid_request"
    assert len(fake.requests) == 1


async def test_admin_reports_the_last_error_when_every_model_fails(no_retry_pause):
    client, fake = client_with(*busy(), status_error(anthropic.RateLimitError, 429))
    with pytest.raises(ModelUnavailable) as caught:
        await ClaudeAdminAgentModel(client, MODELS).react_step("Prepare", [], [])
    assert caught.value.code == "quota_exceeded"
    assert [r["model"] for r in fake.requests] == ["claude-sonnet-5-5", "claude-sonnet-5-5", "claude-sonnet-5"]
