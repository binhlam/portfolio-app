from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from google.genai import errors, types

from app.adapters.outbound.ai.gemini import GeminiLanguageModel
from app.application.ports.chat import ModelUnavailable, ToolDefinition, ToolResult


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
    tools = [ToolDefinition("get_project", "Read", {"type": "object"})]
    turn = await adapter.select_tool("Explain", "project", tools)
    assert turn.calls[0].id == "call-1"
    answer = await adapter.continue_turn(turn, [ToolResult(turn.calls[0], {"id": "project"})], tools, allow_tools=True)
    assert answer.text == "The documented answer." and answer.calls == ()
    first_config = generate.call_args_list[0].kwargs["config"]
    assert first_config.automatic_function_calling.disable is True
    second_contents = generate.call_args_list[1].kwargs["contents"]
    assert second_contents[1].parts[0].thought_signature == b"test-signature"
    assert second_contents[-1].parts[0].function_response.id == "call-1"
    assert second_contents[-1].parts[0].function_response.response == {"result": {"id": "project"}}


async def test_final_round_disables_tools_and_groups_results():
    calls = types.Content(role="model", parts=[
        types.Part(function_call=types.FunctionCall(name="get_project", args={"project_id": "a"}, id="a")),
        types.Part(function_call=types.FunctionCall(name="get_project", args={"project_id": "b"}, id="b")),
    ])
    final = types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(text="Answer.")],
    ))])
    adapter, generate = adapter_with_response(types.GenerateContentResponse(candidates=[types.Candidate(content=calls)]), final)
    tools = [ToolDefinition("get_project", "Read", {"type": "object"})]
    turn = await adapter.select_tool("Compare", None, tools)
    await adapter.continue_turn(
        turn, [ToolResult(turn.calls[0], {"id": "a"}), ToolResult(turn.calls[1], {"error": "missing"}, True)], tools, allow_tools=False,
    )
    config = generate.call_args_list[1].kwargs["config"]
    assert config.tool_config.function_calling_config.mode == "NONE"
    parts = generate.call_args_list[1].kwargs["contents"][-1].parts
    assert [p.function_response.id for p in parts[:2]] == ["a", "b"]
    assert parts[1].function_response.response == {"error": {"error": "missing"}}
    assert "No more lookups" in parts[2].text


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



async def test_reports_implicitly_cached_prompt_tokens():
    response = types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text="Hi")]))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=5000, cached_content_token_count=4096, candidates_token_count=12,
        ),
    )
    adapter, _ = adapter_with_response(response)
    turn = await adapter.select_tool("Explain", "project", [])
    assert (turn.prompt_tokens, turn.cached_tokens, turn.completion_tokens) == (5000, 4096, 12)


@pytest.mark.parametrize(("role", "expected"), [(None, "You are the orchestrator"), ("researcher", "researcher sub-agent")])
async def test_admin_adapter_keeps_role_instructions_with_tool_history(role, expected):
    from app.adapters.outbound.ai.admin_agent_gemini import AdminAgentGeminiAdapter

    adapter = AdminAgentGeminiAdapter("", ["test-model"], 5)
    reply = types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text="Done")]))])
    generate = AsyncMock(return_value=reply)
    adapter.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    history = [
        {"role": "model", "calls": [{"id": "c1", "name": "get_project", "arguments": {}}], "raw_state": None},
        {"role": "tool", "name": "get_project", "call_id": "c1", "result": {"error": "missing"}, "is_error": True},
    ]
    turn = await adapter.react_step("command", history, [], role=role)
    assert turn.text == "Done"
    config = generate.call_args.kwargs["config"]
    assert expected in config.system_instruction
    response = generate.call_args.kwargs["contents"][-1].parts[0].function_response
    assert response.response == {"error": {"error": "missing"}}
