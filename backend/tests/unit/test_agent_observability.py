"""Langfuse agent observability: what each agent sends, token buckets, and failure isolation.

Spans go to an in-memory exporter; nothing is sent to Langfuse.
"""

import json
from dataclasses import dataclass, field
from itertools import count
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai import errors, types
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.adapters.outbound.ai.resilient_gemini import PinnedGeminiLanguageModel
from app.adapters.outbound.observability.langfuse_observer import (
    NOOP,
    AgentObserver,
    ObservedAdminAgent,
    ObservedChat,
    ObservedGateway,
    create_agent_observer,
    gemini_usage,
)
from app.application.ports.chat import ModelUnavailable

_keys = count()


@pytest.fixture
def traced():
    """A real Langfuse client per test (unique key, as the SDK shares clients per key) with captured spans."""
    exporter = InMemorySpanExporter()
    observer = create_agent_observer(
        f"pk-lf-test-{next(_keys)}", "sk-lf-test", "http://127.0.0.1:9", "test", span_exporter=exporter
    )
    assert observer.enabled

    def spans():
        observer.client.flush()
        return {span.name: span for span in exporter.get_finished_spans()}

    yield observer, spans
    observer.shutdown()


def attr(span, key):
    value = span.attributes.get(f"langfuse.{key}")
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def response(prompt=5000, cached=4096, candidates=12, thoughts=300):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text="ok")]))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=prompt, cached_content_token_count=cached,
            candidates_token_count=candidates, thoughts_token_count=thoughts,
        ),
    )


def pinned(observer, *results, level="low"):
    model = PinnedGeminiLanguageModel("", "gemini-test-flash", 5, level, observer)
    call = AsyncMock(side_effect=list(results))
    model.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=call)))
    return model


@dataclass
class Result:
    answer: str
    status: str = "answered"
    sources: list = field(default_factory=lambda: [{"url": "/projects/p"}])


class FakeChat:
    """Stands in for the chat loop: one lookup, one model call."""

    def __init__(self, gateway, model):
        self.gateway, self.model = gateway, model

    async def execute(self, question, project_id=None):
        await self.gateway.call("search_projects", {"keyword": "redis"})
        await self.model._generate([], types.GenerateContentConfig())
        return Result("Binh added Redis.")


def gateway():
    g = AsyncMock()
    g.call.return_value = {"projects": []}
    return g


def test_gemini_usage_uses_non_overlapping_buckets():
    assert gemini_usage(response()) == {
        "input": 904, "input_cached_tokens": 4096, "output": 12, "output_reasoning_tokens": 300,
    }
    assert gemini_usage(SimpleNamespace(usage_metadata=None)) == {}


async def test_without_keys_everything_is_a_no_op():
    observer = create_agent_observer("", "", "https://cloud.langfuse.com", "test")
    assert not observer.enabled
    with observer.request("visitor-chat", input={"question": "q"}) as trace:
        assert trace is NOOP
    chat = ObservedChat(FakeChat(ObservedGateway(gateway(), observer, include_arguments=True),
                                 pinned(observer, response())), observer)
    assert (await chat.execute("q")).answer == "Binh added Redis."


async def test_visitor_trace_holds_question_answer_tool_arguments_and_usage(traced):
    observer, spans = traced
    tools = ObservedGateway(gateway(), observer, include_arguments=True)
    chat = ObservedChat(FakeChat(tools, pinned(observer, response())), observer)
    await chat.execute("How did Binh use Redis?", "part-3")
    found = spans()
    root, tool, generation = found["visitor-chat"], found["search_projects"], found["gemini-test-flash"]
    assert attr(root, "observation.type") == "agent"
    # Plain-text input so Langfuse Sessions shows it as the visitor's message; the project goes to metadata.
    assert root.attributes["langfuse.observation.input"] == "How did Binh use Redis?"
    assert attr(root, "observation.metadata.project_id") == "part-3"
    assert root.attributes["langfuse.observation.output"] == "Binh added Redis."
    assert attr(root, "observation.metadata.status") == "answered"
    assert attr(tool, "observation.type") == "tool"
    assert attr(tool, "observation.input") == {"keyword": "redis"}
    assert attr(generation, "observation.model.parameters") == {"thinking_level": "low"}
    assert attr(generation, "observation.usage_details") == {
        "input": 904, "input_cached_tokens": 4096, "output": 12, "output_reasoning_tokens": 300,
    }
    # The prompt never leaves the server, and every observation belongs to the visitor trace.
    assert "langfuse.observation.input" not in generation.attributes
    for span in (tool, generation):
        assert span.parent.span_id == root.context.span_id
        assert span.attributes["langfuse.trace.name"] == "visitor-chat"
        assert span.attributes["langfuse.trace.tags"] == ("visitor-chat",)


async def test_admin_trace_holds_command_and_reply_but_no_tool_or_attachment_text(traced):
    observer, spans = traced
    tools = ObservedGateway(gateway(), observer, include_arguments=False)
    model = pinned(observer, response())

    class Agent:
        model = "inner"

        async def execute(self, **kwargs):
            await tools.call("edit_project_body", {"project_id": "p", "edits": [{"find": "secret draft text"}]})
            await model._generate([], types.GenerateContentConfig())
            return {"steps": [1, 2], "proposal": {"operations": [{}]}, "answer": "Prepared the edit for review."}

        async def revise(self, *args):
            return "revised"

    agent = ObservedAdminAgent(Agent(), observer)
    attachment = SimpleNamespace(filename="cv.pdf", content=b"private attachment bytes")
    await agent.execute(user_command="Fix the second paragraph of Part 3", user_email="owner@example.test",
                        conversation_id="conversation-123456789", attachment=attachment, attached_document=None)
    assert await agent.revise("x") == "revised"
    assert agent.model == "inner"
    found = spans()
    root, tool = found["admin-agent"], found["edit_project_body"]
    assert root.attributes["langfuse.observation.input"] == "Fix the second paragraph of Part 3"
    assert attr(root, "observation.metadata.attachment") is True
    assert root.attributes["langfuse.observation.output"] == "Prepared the edit for review."
    assert attr(root, "observation.metadata.steps") == 2
    assert attr(root, "observation.metadata.operations") == 1
    # Tool arguments, attachment content and the owner's e-mail never leave the server.
    assert "langfuse.observation.input" not in tool.attributes
    everything = " ".join(str(v) for span in found.values() for v in span.attributes.values())
    for private in ("secret draft text", "private attachment bytes", "cv.pdf", "owner@example.test"):
        assert private not in everything, private
    assert found["gemini-test-flash"].attributes["langfuse.trace.tags"] == ("admin-agent",)


async def test_failed_model_attempt_is_an_error_generation_and_still_raises(traced, monkeypatch):
    monkeypatch.setattr("app.adapters.outbound.ai.resilient_gemini.asyncio.sleep", AsyncMock())
    observer, spans = traced
    model = pinned(observer, *[errors.ClientError(429, {"error": {"message": "quota"}})] * 2)
    with observer.request("visitor-chat", input={"question": "q"}):
        with pytest.raises(ModelUnavailable):
            await model._generate([], types.GenerateContentConfig())
    generation = spans()["gemini-test-flash"]
    assert attr(generation, "observation.level") == "ERROR"


async def test_truncated_answer_keeps_its_usage_and_is_marked_as_error(traced):
    observer, spans = traced
    truncated = response()
    truncated.candidates[0].finish_reason = types.FinishReason.MAX_TOKENS
    with pytest.raises(ModelUnavailable):
        await pinned(observer, truncated)._generate([], types.GenerateContentConfig())
    generation = spans()["gemini-test-flash"]
    assert attr(generation, "observation.level") == "ERROR"
    assert attr(generation, "observation.status_message") == "truncated_response"
    assert attr(generation, "observation.usage_details")["output"] == 12


async def test_a_broken_observability_client_never_breaks_the_request():
    class Broken:
        def start_as_current_observation(self, **kwargs):
            raise RuntimeError("langfuse unavailable")

        def shutdown(self):
            raise RuntimeError("still unavailable")

    observer = AgentObserver(Broken())
    chat = ObservedChat(FakeChat(ObservedGateway(gateway(), observer, include_arguments=True),
                                 pinned(observer, response())), observer)
    assert (await chat.execute("q")).answer == "Binh added Redis."
    observer.shutdown()


async def test_visitor_questions_of_one_tab_share_a_session(traced):
    from app.adapters.request_context import chat_session

    observer, spans = traced
    chat = ObservedChat(FakeChat(ObservedGateway(gateway(), observer, include_arguments=True),
                                 pinned(observer, response())), observer)
    token = chat_session.set("tab-session-1234")
    try:
        await chat.execute("First question")
    finally:
        chat_session.reset(token)
    found = spans()
    for name in ("visitor-chat", "search_projects", "gemini-test-flash"):
        assert found[name].attributes["session.id"] == "tab-session-1234", name
    assert found["visitor-chat"].resource.attributes["service.name"] == "portfolio-backend"


async def test_admin_conversation_is_the_session(traced):
    observer, spans = traced

    class Agent:
        async def execute(self, **kwargs):
            return {"steps": [], "proposal": {"operations": []}}

    await ObservedAdminAgent(Agent(), observer).execute(command="x", conversation_id="conversation-123456789")
    assert spans()["admin-agent"].attributes["session.id"] == "conversation-123456789"


async def test_no_session_leaves_the_trace_unsessioned(traced):
    observer, spans = traced
    with observer.request("visitor-chat", input={"question": "q"}):
        pass
    assert "session.id" not in spans()["visitor-chat"].attributes
