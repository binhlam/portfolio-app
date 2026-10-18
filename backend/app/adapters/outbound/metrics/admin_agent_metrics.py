from __future__ import annotations

import logging
from prometheus_client import REGISTRY, Counter, Histogram

logger = logging.getLogger("admin.agent.metrics")


def _get_or_create_counter(name: str, documentation: str, labelnames: list[str]) -> Counter:
    try:
        return Counter(name, documentation, labelnames)
    except ValueError:
        # Already registered in REGISTRY
        for collector in REGISTRY._names_to_collectors.values():
            if hasattr(collector, "_name") and collector._name == name:
                return collector
        return Counter(name, documentation, labelnames)


def _get_or_create_histogram(
    name: str, documentation: str, labelnames: list[str], buckets: list[float]
) -> Histogram:
    try:
        return Histogram(name, documentation, labelnames, buckets=buckets)
    except ValueError:
        for collector in REGISTRY._names_to_collectors.values():
            if hasattr(collector, "_name") and collector._name == name:
                return collector
        return Histogram(name, documentation, labelnames, buckets=buckets)


ADMIN_AGENT_COMMANDS_TOTAL = _get_or_create_counter(
    "admin_agent_commands_total",
    "Total natural language commands received by Admin Agent",
    ["status"],
)

ADMIN_AGENT_TOOL_CALLS_TOTAL = _get_or_create_counter(
    "admin_agent_tool_calls_total",
    "Total tool calls executed by Admin Agent",
    ["tool_name", "status"],
)

ADMIN_AGENT_TOKENS_TOTAL = _get_or_create_counter(
    "admin_agent_tokens_total",
    "Total tokens consumed by Admin Agent",
    ["token_type"],
)

ADMIN_AGENT_LATENCY_SECONDS = _get_or_create_histogram(
    "admin_agent_latency_seconds",
    "End-to-end Admin Agent execution latency in seconds",
    ["status"],
    buckets=[0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)


class PrometheusAgentMetricsRecorder:
    """Implements AgentMetricsPort using prometheus_client."""

    def record_command(self, status: str) -> None:
        try:
            ADMIN_AGENT_COMMANDS_TOTAL.labels(status=status).inc()
        except Exception as exc:
            logger.debug("Failed to record command metric: %s", exc)

    def record_tool_call(self, tool_name: str, status: str) -> None:
        try:
            ADMIN_AGENT_TOOL_CALLS_TOTAL.labels(tool_name=tool_name, status=status).inc()
        except Exception as exc:
            logger.debug("Failed to record tool call metric: %s", exc)

    def record_tokens(self, prompt_tokens: int, completion_tokens: int) -> None:
        try:
            if prompt_tokens > 0:
                ADMIN_AGENT_TOKENS_TOTAL.labels(token_type="prompt").inc(prompt_tokens)
            if completion_tokens > 0:
                ADMIN_AGENT_TOKENS_TOTAL.labels(token_type="completion").inc(completion_tokens)
        except Exception as exc:
            logger.debug("Failed to record token metric: %s", exc)

    def record_latency(self, seconds: float, status: str) -> None:
        try:
            ADMIN_AGENT_LATENCY_SECONDS.labels(status=status).observe(seconds)
        except Exception as exc:
            logger.debug("Failed to record latency metric: %s", exc)
