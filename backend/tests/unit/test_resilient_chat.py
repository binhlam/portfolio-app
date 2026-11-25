import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from google.genai import errors, types

from app.adapters.outbound.ai.resilient_gemini import PinnedGeminiLanguageModel
from app.application.ports.chat import ModelTurn, ModelUnavailable, ToolCall, ToolDefinition
from app.application.use_cases.answer_project_question import AnswerProjectQuestion, ChatFailure
from app.application.use_cases.resilient_chat import ResilientChat


def gateway():
    g = AsyncMock()
    g.discover.return_value = [ToolDefinition("get_project", "Read", {})]
    g.call.return_value = {"id": "p", "title": "Evidence"}
    return g


def model(tag):
    m = AsyncMock()
    m.select_tool.return_value = ModelTurn((ToolCall("get_project", {"project_id": "p"}),), tag)
    m.continue_turn.return_value = ModelTurn((), text="A grounded answer.")
    return m


async def test_answer_failure_restarts_selection_and_never_reuses_provider_state():
    g, first, second = gateway(), model("signed-A"), model("signed-B")
    first.continue_turn.side_effect = ModelUnavailable("provider_error", "Unavailable")
    use_case = ResilientChat(
        [("A", AnswerProjectQuestion(first, g)), ("B", AnswerProjectQuestion(second, g))]
    )
    result = await use_case.execute("Explain", "p")
    assert result.answer == "A grounded answer."
    assert [t.data["model"] for t in result.trace if t.step == "model_attempt"] == ["A", "B"]
    assert any(t.step == "model_retry" for t in result.trace)
    assert second.continue_turn.await_args.args[0].state == "signed-B"
    second.select_tool.assert_awaited_once()
    assert g.call.await_count == 2  # Both are public reads; Redis may serve the repeated result.
    await use_case.execute("Explain", "p")
    assert first.select_tool.await_count == 1  # Cooldown skips the known failing model.


@pytest.mark.parametrize("code", ["invalid_api_key", "billing_unavailable", "invalid_request"])
async def test_nontransient_failures_do_not_switch_models(code):
    g, first, second = gateway(), model("A"), model("B")
    first.select_tool.side_effect = ModelUnavailable(code, "Safe error")
    with pytest.raises(ChatFailure) as e:
        await ResilientChat(
            [("A", AnswerProjectQuestion(first, g)), ("B", AnswerProjectQuestion(second, g))]
        ).execute("Explain")
    assert e.value.code == code
    second.select_tool.assert_not_awaited()


@pytest.mark.parametrize(
    "code",
    [
        "quota_exceeded",
        "model_unavailable",
        "provider_timeout",
        "empty_response",
        "truncated_response",
    ],
)
async def test_transient_or_unusable_provider_result_uses_next_model(code):
    g, first, second = gateway(), model("A"), model("B")
    first.select_tool.side_effect = ModelUnavailable(code, "Safe error", retry_after=90)
    r = await ResilientChat(
        [("A", AnswerProjectQuestion(first, g)), ("B", AnswerProjectQuestion(second, g))]
    ).execute("Explain")
    assert r.status == "answered"
    second.select_tool.assert_awaited_once()


async def test_total_deadline_cancels_without_more_attempts():
    entered = asyncio.Event()

    async def slow(*args):
        entered.set()
        await asyncio.sleep(10)

    a, b = AsyncMock(), AsyncMock()
    a.execute.side_effect = slow
    with pytest.raises(ChatFailure) as e:
        await ResilientChat([("A", a), ("B", b)], total_timeout=0.01).execute("Explain")
    assert entered.is_set() and e.value.code == "timeout"
    b.execute.assert_not_awaited()


async def test_cancellation_propagates_without_fallback():
    a, b = AsyncMock(), AsyncMock()
    a.execute.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await ResilientChat([("A", a), ("B", b)]).execute("Explain")
    b.execute.assert_not_awaited()


async def test_unsupported_and_invalid_tool_never_fall_back_to_weaker_policy():
    g, first, second = gateway(), model("A"), model("B")
    first.select_tool.return_value = ModelTurn(())
    assert (
        await ResilientChat(
            [("A", AnswerProjectQuestion(first, g)), ("B", AnswerProjectQuestion(second, g))]
        ).execute("Poem")
    ).status == "unsupported"
    first.select_tool.return_value = ModelTurn((ToolCall("delete_project", {"id": "p"}),))
    with pytest.raises(ChatFailure):
        await ResilientChat(
            [("A", AnswerProjectQuestion(first, g)), ("B", AnswerProjectQuestion(second, g))]
        ).execute("Delete")
    second.select_tool.assert_not_awaited()
    g.call.assert_not_awaited()


def pinned(*results):
    m = PinnedGeminiLanguageModel("", "pinned-model", 12)
    call = AsyncMock(side_effect=list(results))
    m.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=call)))
    return m, call


async def test_one_transient_retry_then_success(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr("app.adapters.outbound.ai.resilient_gemini.asyncio.sleep", sleep)
    response = types.GenerateContentResponse()
    m, call = pinned(errors.ServerError(503, {"error": {"message": "private"}}), response)
    assert await m._generate([], types.GenerateContentConfig()) is response
    assert call.await_count == 2
    assert {c.kwargs["model"] for c in call.await_args_list} == {"pinned-model"}
    assert 0.25 <= sleep.await_args.args[0] <= 0.75


@pytest.mark.parametrize(
    "code,expected",
    [
        (400, "invalid_request"),
        (401, "invalid_api_key"),
        (402, "billing_unavailable"),
        (403, "invalid_api_key"),
        (404, "model_unavailable"),
        (429, "quota_exceeded"),
    ],
)
async def test_provider_error_classification_and_no_payload_leak(code, expected):
    m, call = pinned(errors.ClientError(code, {"error": {"message": "private-provider-payload"}}))
    with pytest.raises(ModelUnavailable) as e:
        await m._generate([], types.GenerateContentConfig())
    assert e.value.code == expected
    assert "private-provider-payload" not in str(e.value)
    assert call.await_count == 1


async def test_timeout_switches_instead_of_repeating_slow_request():
    m, call = pinned(httpx.ReadTimeout("private"))
    with pytest.raises(ModelUnavailable) as e:
        await m._generate([], types.GenerateContentConfig())
    assert e.value.code == "provider_timeout" and call.await_count == 1


async def test_partial_token_limited_answer_is_not_returned_as_complete():
    r = types.GenerateContentResponse(
        candidates=[types.Candidate(finish_reason=types.FinishReason.MAX_TOKENS)]
    )
    m, _ = pinned(r)
    with pytest.raises(ModelUnavailable) as e:
        await m._generate([], types.GenerateContentConfig())
    assert e.value.code == "truncated_response"


async def test_all_models_unavailable_fail_fast_during_cooldown_then_recover(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("app.application.use_cases.resilient_chat.monotonic", lambda: clock[0])
    g, first, second = gateway(), model("A"), model("B")
    first.select_tool.side_effect = ModelUnavailable("quota_exceeded", "Safe error", retry_after=90)
    second.select_tool.side_effect = ModelUnavailable("provider_error", "Safe error")
    chat = ResilientChat(
        [("A", AnswerProjectQuestion(first, g)), ("B", AnswerProjectQuestion(second, g))]
    )
    with pytest.raises(ChatFailure):
        await chat.execute("Explain")
    with pytest.raises(ChatFailure) as e:
        await chat.execute("Explain")
    assert e.value.code == "provider_unavailable"
    assert first.select_tool.await_count == second.select_tool.await_count == 1
    clock[0] += 31
    second.select_tool.side_effect = None
    assert (await chat.execute("Explain")).status == "answered"
    assert first.select_tool.await_count == 1  # Provider's longer Retry-After still applies.
    clock[0] += 60
    first.select_tool.side_effect = None
    assert (await chat.execute("Explain")).status == "answered"
    assert first.select_tool.await_count == 2  # Recover to the configured primary.


async def test_long_retry_after_does_not_hold_chat_slot_sleeping(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr("app.adapters.outbound.ai.resilient_gemini.asyncio.sleep", sleep)
    error = errors.ServerError(
        503,
        {"error": {"message": "private"}},
        response=httpx.Response(503, headers={"retry-after": "120"}),
    )
    m, call = pinned(error)
    with pytest.raises(ModelUnavailable) as e:
        await m._generate([], types.GenerateContentConfig())
    assert e.value.retry_after == 120
    assert call.await_count == 1
    sleep.assert_not_awaited()


async def test_sdk_retry_is_disabled_to_avoid_multiplying_attempts(monkeypatch):
    from unittest.mock import MagicMock

    client = MagicMock()
    monkeypatch.setattr("app.adapters.outbound.ai.gemini.genai.Client", client)
    PinnedGeminiLanguageModel("synthetic-test-key", "model", 20)
    assert client.call_args.kwargs["http_options"].retry_options.attempts == 1


async def test_provider_call_deadline_releases_for_fallback():
    m, call = pinned()
    m.timeout_seconds = 0.01

    async def slow(**kwargs):
        await asyncio.sleep(10)

    call.side_effect = slow
    with pytest.raises(ModelUnavailable) as e:
        await m._generate([], types.GenerateContentConfig())
    assert e.value.code == "provider_timeout"
    assert call.await_count == 1
