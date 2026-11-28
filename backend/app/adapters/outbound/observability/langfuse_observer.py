"""Agent observability in Langfuse: one trace per agent request, one generation per model call and
one tool observation per MCP call. Without keys every method is a no-op, so local runs and CI are
unchanged.

What leaves the server is decided here, per agent:
- visitor chat: the visitor's question and the answer, and tool arguments (search keywords, IDs);
- Admin Agent: the owner's command and the agent's final reply, plus names, statuses, counts, tokens
  and timings — never tool arguments or results, draft content, attachments or document text;
- model calls (both agents): model, thinking level and token usage — never prompts or model thoughts.
Observability never fails a request: setup or update errors are logged and ignored.
"""

import logging
from contextlib import contextmanager
from typing import Any

from app.adapters.request_context import chat_session

logger = logging.getLogger("agent.observability")


class _NoopObservation:
    def update(self, **kwargs: Any) -> None:
        pass


NOOP = _NoopObservation()


class _SafeObservation:
    """Forwards updates to a Langfuse observation, swallowing SDK errors."""

    def __init__(self, observation):
        self._observation = observation

    def update(self, **kwargs: Any) -> None:
        try:
            self._observation.update(**kwargs)
        except Exception:  # noqa: BLE001 - observability must not break the request
            logger.warning("langfuse_update_failed", exc_info=True)


def _error_code(exc: BaseException) -> str:
    return str(getattr(exc, "code", None) or type(exc).__name__)[:100]


def gemini_usage(response: Any) -> dict[str, int]:
    """Gemini usage as Langfuse's non-overlapping buckets.

    Gemini's prompt count includes cached tokens and its candidate count excludes thinking tokens,
    so cached tokens are moved out of "input" and thinking tokens are reported separately.
    """
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return {}
    prompt = usage.prompt_token_count or 0
    cached = min(usage.cached_content_token_count or 0, prompt)
    return {
        "input": prompt - cached,
        "input_cached_tokens": cached,
        "output": usage.candidates_token_count or 0,
        "output_reasoning_tokens": usage.thoughts_token_count or 0,
    }


class AgentObserver:
    """Thin facade over the Langfuse client; ``AgentObserver()`` is the disabled default."""

    def __init__(self, client: Any = None):
        self.client = client

    @property
    def enabled(self) -> bool:
        return self.client is not None

    @contextmanager
    def _observe(
        self, *, trace_name: str | None = None, tags: list[str] | None = None,
        session_id: str | None = None, **kwargs: Any,
    ):
        if self.client is None:
            yield NOOP
            return
        try:
            manager = self.client.start_as_current_observation(**kwargs)
            observation = manager.__enter__()
        except Exception:  # noqa: BLE001
            logger.warning("langfuse_observation_failed", exc_info=True)
            yield NOOP
            return
        propagation = None
        if trace_name:
            try:
                from langfuse import propagate_attributes

                propagation = propagate_attributes(trace_name=trace_name, tags=tags, session_id=session_id)
                propagation.__enter__()
            except Exception:  # noqa: BLE001
                logger.warning("langfuse_propagation_failed", exc_info=True)
                propagation = None
        safe = _SafeObservation(observation)
        error: BaseException | None = None
        try:
            yield safe
        except BaseException as exc:
            error = exc
            safe.update(level="ERROR", status_message=_error_code(exc))
            raise
        finally:
            for active in (propagation, manager):
                if active is None:
                    continue
                try:
                    if error is None:
                        active.__exit__(None, None, None)
                    else:
                        active.__exit__(type(error), error, error.__traceback__)
                except Exception:  # noqa: BLE001
                    logger.warning("langfuse_close_failed", exc_info=True)

    def request(
        self, agent: str, *, input: Any = None, session_id: str | None = None, metadata: dict | None = None,
    ):
        """Root observation of one agent request; ``agent`` becomes the trace name and tag.

        ``session_id`` groups the requests of one conversation into a Langfuse session. Keep ``input``
        and the later ``output`` as plain text: Langfuse Sessions shows plain text as chat messages and
        a JSON object only as "JSON-only message"; supporting fields belong in ``metadata``.
        """
        return self._observe(
            name=agent, as_type="agent", input=input, trace_name=agent, tags=[agent],
            session_id=session_id or None,
            metadata={k: v for k, v in (metadata or {}).items() if v is not None} or None,
        )

    def generation(self, model: str, thinking_level: str | None):
        return self._observe(
            name=model, as_type="generation", model=model,
            model_parameters={"thinking_level": thinking_level or "default"},
        )

    def tool(self, name: str, arguments: dict | None = None):
        return self._observe(name=name, as_type="tool", input=arguments)

    def shutdown(self) -> None:
        if self.client is None:
            return
        try:
            self.client.shutdown()
        except Exception:  # noqa: BLE001
            logger.warning("langfuse_shutdown_failed", exc_info=True)


def create_agent_observer(
    public_key: str, secret_key: str, base_url: str, environment: str, *, span_exporter: Any = None
) -> AgentObserver:
    """Langfuse on its own tracer provider, so the admin's local spans are never exported."""
    if not (public_key and secret_key):
        return AgentObserver()
    try:
        from langfuse import Langfuse
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider

        provider = TracerProvider(resource=Resource.create({"service.name": "portfolio-backend"}))
        client = Langfuse(
            public_key=public_key, secret_key=secret_key, base_url=base_url,
            environment=environment, tracer_provider=provider, span_exporter=span_exporter,
        )
    except Exception:  # noqa: BLE001 - a broken observability setup must not stop the app
        logger.warning("langfuse_setup_failed", exc_info=True)
        return AgentObserver()
    return AgentObserver(client)


class ObservedChat:
    """Visitor chat: the question and answer are the trace input and output; the tab's session groups them."""

    def __init__(self, chat: Any, observer: AgentObserver):
        self.chat, self.observer = chat, observer

    async def execute(self, question: str, project_id: str | None = None):
        with self.observer.request(
            "visitor-chat", input=question, metadata={"project_id": project_id},
            session_id=chat_session.get(),
        ) as trace:
            result = await self.chat.execute(question, project_id)
            trace.update(output=result.answer, metadata={"status": result.status, "sources": len(result.sources)})
            return result


class ObservedGateway:
    """MCP tool calls; arguments are sent only when the agent's policy allows text to leave."""

    def __init__(self, gateway: Any, observer: AgentObserver, *, include_arguments: bool):
        self.gateway, self.observer, self.include_arguments = gateway, observer, include_arguments

    async def discover(self):
        return await self.gateway.discover()

    async def call(self, name: str, arguments: dict):
        with self.observer.tool(name, arguments if self.include_arguments else None):
            return await self.gateway.call(name, arguments)


class ObservedAdminAgent:
    """Admin Agent: the command and the final reply, never tool arguments, drafts or attachments."""

    def __init__(self, agent: Any, observer: AgentObserver):
        self.agent, self.observer = agent, observer

    @property
    def model(self):
        return self.agent.model

    @model.setter
    def model(self, value):
        self.agent.model = value

    async def execute(self, **kwargs: Any):
        # One admin conversation (the chat panel's conversation_id) is one Langfuse session.
        conversation = kwargs.get("conversation_id")
        # The owner's command and the final reply make the conversation readable in Langfuse Sessions.
        # Attachments only appear as a flag; their content and every draft stay on the server.
        attached = bool(kwargs.get("attached_document") or kwargs.get("attachment"))
        with self.observer.request(
            "admin-agent", input=kwargs.get("user_command"), metadata={"attachment": attached},
            session_id=str(conversation) if conversation else None,
        ) as trace:
            result = await self.agent.execute(**kwargs)
            proposal = result.get("proposal") or {}
            trace.update(output=result.get("answer"), metadata={
                "steps": len(result.get("steps") or []),
                "operations": len(proposal.get("operations") or []),
            })
            return result

    def __getattr__(self, name: str):
        return getattr(self.agent, name)
