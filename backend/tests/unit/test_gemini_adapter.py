from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from google.genai import errors, types

from app.adapters.outbound.ai.gemini import GeminiLanguageModel
from app.application.ports.chat import ModelUnavailable, ToolDefinition


def adapter_with_response(*responses):
    adapter = GeminiLanguageModel("", ["test-model"], 5)
    generate = AsyncMock(side_effect=list(responses))
    adapter.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    return adapter, generate


async def test_missing_key_never_calls_provider():
    adapter = GeminiLanguageModel("", ["test-model"], 5)
    with pytest.raises(ModelUnavailable) as captured:
        await adapter.select_tool("Explain", "project", [])
    assert captured.value.code == "missing_api_key"


async def test_keeps_signed_model_content_and_uses_explicit_tool_execution():
    signed = types.Content(role="model", parts=[types.Part(
        function_call=types.FunctionCall(name="get_project", args={"project_id": "project"}, id="call-1"),
        thought_signature=b"test-signature",
    )])
    first = types.GenerateContentResponse(candidates=[types.Candidate(content=signed)])
    final = types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(text="The documented answer.")],
    ))])
    adapter, generate = adapter_with_response(first, final)
    turn = await adapter.select_tool("Explain", "project", [ToolDefinition("get_project", "Read", {"type": "object"})])
    answer = await adapter.answer(turn, turn.calls[0], {"id": "project"})
    assert answer == "The documented answer."
    first_config = generate.call_args_list[0].kwargs["config"]
    assert first_config.automatic_function_calling.disable is True
    second_contents = generate.call_args_list[1].kwargs["contents"]
    assert second_contents[1].parts[0].thought_signature == b"test-signature"
    assert second_contents[-1].parts[0].function_response.id == "call-1"
    assert second_contents[-1].parts[0].function_response.response == {"result": {"id": "project"}}


async def test_maps_quota_errors_without_leaking_provider_payload():
    adapter, _ = adapter_with_response(errors.ClientError(429, {"error": {"message": "secret-provider-payload"}}))
    with pytest.raises(ModelUnavailable) as captured:
        await adapter.select_tool("Explain", "project", [])
    assert captured.value.code == "quota_exceeded"
    assert "secret-provider-payload" not in str(captured.value)


async def test_empty_provider_response_is_failure():
    adapter, _ = adapter_with_response(types.GenerateContentResponse())
    with pytest.raises(ModelUnavailable) as captured:
        await adapter.select_tool("Explain", "project", [])
    assert captured.value.code == "empty_response"


async def test_client_resources_are_closed():
    adapter = GeminiLanguageModel("", ["test-model"], 5)
    adapter.client = SimpleNamespace(aio=SimpleNamespace(aclose=AsyncMock()), close=MagicMock())
    await adapter.close()
    adapter.client.aio.aclose.assert_awaited_once()
    adapter.client.close.assert_called_once()

