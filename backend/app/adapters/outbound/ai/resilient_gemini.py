"""Bounded provider retries for one pinned model; model failover lives outside it."""

import asyncio
import random
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from google.genai import errors, types

from app.adapters.outbound.ai.gemini import GeminiLanguageModel
from app.adapters.outbound.observability.langfuse_observer import AgentObserver, gemini_usage
from app.application.ports.chat import ModelUnavailable


def retry_delay(exc) -> float:
    value = getattr(getattr(exc, "response", None), "headers", {}).get("retry-after")
    if not value:
        return 0
    try:
        delay = float(value)
    except ValueError:
        try:
            delay = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return 0
    return max(0, delay) if 0 <= delay < float("inf") else 0


class PinnedGeminiLanguageModel(GeminiLanguageModel):
    """Never forwards another model's signed function-call history."""

    def __init__(
        self, api_key: str, model: str, timeout_seconds: float, thinking_level: str | None = None,
        observer: AgentObserver | None = None,
    ):
        super().__init__(api_key, [model], timeout_seconds, sdk_attempts=1)
        self.timeout_seconds = timeout_seconds
        # None keeps the model's default thinking; levels a model does not support fail with HTTP 400.
        self.thinking_level = thinking_level
        # Each provider attempt becomes one Langfuse generation (usage only, never prompt text).
        self.observer = observer or AgentObserver()

    async def _generate(self, contents, config):
        if self.client is None or not self.models:
            raise ModelUnavailable("missing_api_key", "Chat is not connected yet.")
        if self.thinking_level:
            config = config.model_copy(update={
                "thinking_config": types.ThinkingConfig(thinking_level=self.thinking_level),
            })
        for attempt in range(2):
            try:
                with self.observer.generation(self.models[0], self.thinking_level) as generation:
                    async with asyncio.timeout(self.timeout_seconds):
                        response = await self.client.aio.models.generate_content(
                            model=self.models[0],
                            contents=contents,
                            config=config,
                        )
                    generation.update(usage_details=gemini_usage(response))
                    if any(
                        c.finish_reason == types.FinishReason.MAX_TOKENS
                        for c in response.candidates or []
                    ):
                        raise ModelUnavailable(
                            "truncated_response", "The model could not finish its answer."
                        )
                return response
            except errors.APIError as exc:
                delay = retry_delay(exc)
                if exc.code in (401, 403):
                    raise ModelUnavailable(
                        "invalid_api_key", "The model provider rejected access."
                    ) from exc
                if exc.code == 402:
                    raise ModelUnavailable(
                        "billing_unavailable", "The model provider requires account attention."
                    ) from exc
                if exc.code == 429:
                    raise ModelUnavailable(
                        "quota_exceeded",
                        "The model is temporarily rate limited.",
                        retry_after=delay,
                    ) from exc
                if exc.code == 404:
                    raise ModelUnavailable(
                        "model_unavailable", "The configured model is unavailable."
                    ) from exc
                if exc.code not in (408, 500, 502, 503, 504):
                    raise ModelUnavailable(
                        "invalid_request", "The model request could not be accepted."
                    ) from exc
                # A long Retry-After should trigger failover, not occupy a chat slot sleeping.
                if attempt == 0 and delay <= 1:
                    await asyncio.sleep(max(delay, random.uniform(0.25, 0.75)))
                    continue
                raise ModelUnavailable(
                    "provider_error", "The model is temporarily unavailable.", retry_after=delay
                ) from exc
            except (httpx.TimeoutException, TimeoutError) as exc:
                raise ModelUnavailable(
                    "provider_timeout", "The model did not respond in time."
                ) from exc
            except httpx.TransportError as exc:
                raise ModelUnavailable(
                    "provider_unreachable", "The model could not be reached."
                ) from exc
