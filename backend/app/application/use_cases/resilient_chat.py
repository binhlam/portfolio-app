"""Restart a read-only visitor turn on a configured standby model."""

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from time import monotonic
from uuid import uuid4

from app.application.use_cases.answer_project_question import (
    AnswerProjectQuestion,
    ChatFailure,
    ChatResult,
    TraceEvent,
)

RETRYABLE = frozenset(
    {
        "quota_exceeded",
        "model_unavailable",
        "provider_error",
        "provider_timeout",
        "provider_unreachable",
        "empty_response",
        "truncated_response",
    }
)


class ResilientChat:
    def __init__(
        self,
        attempts: Sequence[tuple[str, AnswerProjectQuestion]],
        *,
        total_timeout: float = 50.0,
        cooldown_seconds: float = 30.0,
    ):
        self.attempts = tuple(attempts)
        self.total_timeout = total_timeout
        self.cooldown_seconds = cooldown_seconds
        self.unavailable_until: dict[str, float] = {}

    async def execute(self, question: str, project_id: str | None = None) -> ChatResult:
        started = monotonic()
        request_id = str(uuid4())
        history: list[TraceEvent] = []
        last_failure = None
        try:
            async with asyncio.timeout(self.total_timeout):
                for attempt_index, (name, use_case) in enumerate(self.attempts):
                    if self.unavailable_until.get(name, 0) > monotonic():
                        continue
                    offset = round((monotonic() - started) * 1000)
                    history.append(
                        TraceEvent(
                            "model_attempt",
                            "Starting a configured model attempt",
                            offset,
                            {"model": name, "attempt": attempt_index + 1},
                        )
                    )
                    try:
                        # A fresh use case/model turn discards the failed model's provider state.
                        result = await use_case.execute(question, project_id)
                        trace = [
                            *history,
                            *(replace(t, elapsed_ms=t.elapsed_ms + offset) for t in result.trace),
                        ]
                        return replace(result, request_id=request_id, trace=trace)
                    except ChatFailure as exc:
                        last_failure = exc
                        if exc.code not in RETRYABLE:
                            raise ChatFailure(
                                exc.code,
                                str(exc),
                                request_id,
                                [
                                    *history,
                                    *(
                                        replace(t, elapsed_ms=t.elapsed_ms + offset)
                                        for t in exc.trace
                                    ),
                                ],
                            ) from exc
                        if exc.code not in {"empty_response", "truncated_response"}:
                            self.unavailable_until[name] = monotonic() + max(
                                self.cooldown_seconds, exc.retry_after
                            )
                        history.extend(
                            replace(t, elapsed_ms=t.elapsed_ms + offset) for t in exc.trace
                        )
                        history.append(
                            TraceEvent(
                                "model_retry",
                                "A model attempt failed; checking the configured fallback",
                                round((monotonic() - started) * 1000),
                                {"model": name, "code": exc.code},
                            )
                        )
        except TimeoutError as exc:
            raise ChatFailure(
                "timeout",
                "The answer could not finish in time. Please try again.",
                request_id,
                history,
            ) from exc
        code = last_failure.code if last_failure else "provider_unavailable"
        raise ChatFailure(
            code,
            "The configured models are temporarily unavailable. Please try again shortly.",
            request_id,
            history,
        )
