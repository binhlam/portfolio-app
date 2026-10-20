from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import errors, types

from app.adapters.outbound.ai.admin_agent_gemini import AdminAgentGeminiAdapter
from app.application.ports.chat import ModelUnavailable


def response(*parts):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=list(parts)))]
    )


async def test_admin_fallback_uses_transcript_without_foreign_signatures(monkeypatch):
    monkeypatch.setattr("app.adapters.outbound.ai.resilient_gemini.asyncio.sleep", AsyncMock())
    signed = response(
        types.Part(
            function_call=types.FunctionCall(name="get_project", args={"project_id": "p"}, id="c1"),
            thought_signature=b"primary-signature",
        )
    )
    success = response(types.Part(text="The candidate is ready for review."))
    call = AsyncMock(
        side_effect=[
            signed,
            errors.ServerError(503, {}),
            errors.ServerError(503, {}),
            success,
            success,
        ]
    )
    model = AdminAgentGeminiAdapter("", ["gemini-3.8-flash", "gemini-3.6-flash"])
    model.client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=call))
    )
    first = await model.react_step("Read p", [], [])
    history = [
        {
            "role": "model",
            "calls": [{"id": "c1", "name": "get_project", "arguments": {"project_id": "p"}}],
            "raw_state": first.raw_state,
        },
        {
            "role": "tool",
            "name": "get_project",
            "call_id": "c1",
            "result": {"title": "Current candidate"},
        },
    ]
    second = await model.react_step("Read p", history, [])
    assert second.raw_state.model == "gemini-3.6-flash"
    assert (
        call.await_args_list[1].kwargs["contents"][1].parts[0].thought_signature
        == b"primary-signature"
    )
    fallback = call.await_args_list[3].kwargs["contents"]
    assert all(
        not part.thought_signature and not part.function_call and not part.function_response
        for c in fallback
        for part in c.parts
    )
    assert "Current candidate" in fallback[0].parts[0].text
    history.append({"role": "model", "raw_state": second.raw_state, "text": second.text})
    await model.react_step("Read p", history, [])
    assert call.await_args.kwargs["model"] == "gemini-3.6-flash"  # Sticky within this request.


async def test_admin_invalid_request_does_not_switch_or_execute_tools():
    call = AsyncMock(side_effect=errors.ClientError(400, {"error": {"message": "private"}}))
    model = AdminAgentGeminiAdapter("", ["gemini-3.8-flash", "gemini-3.6-flash"])
    model.client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=call))
    )
    with pytest.raises(ModelUnavailable) as caught:
        await model.react_step("Prepare", [], [])
    assert caught.value.code == "invalid_request"
    assert call.await_count == 1
