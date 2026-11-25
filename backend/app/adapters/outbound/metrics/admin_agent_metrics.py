"""Low-cardinality metrics. Never include commands, identities, document text or tool arguments."""

from prometheus_client import Counter, Histogram

COMMANDS = Counter("admin_agent_commands_total", "Admin preparation commands", ["status"])
TOOLS = Counter(
    "admin_agent_tool_calls_total", "Admin preparation tool calls", ["tool_name", "status"]
)
TOKENS = Counter("admin_agent_tokens_total", "Admin model token consumption", ["token_type"])
LATENCY = Histogram(
    "admin_agent_latency_seconds",
    "Admin preparation latency",
    ["status"],
    buckets=[0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 180],
)


class PrometheusAgentMetricsRecorder:
    def record_command(self, status):
        COMMANDS.labels(status=status).inc()

    def record_tool_call(self, tool_name, status):
        TOOLS.labels(tool_name=tool_name, status=status).inc()

    def record_tokens(self, prompt_tokens, completion_tokens, cached_tokens=0):
        TOKENS.labels(token_type="prompt").inc(max(0, prompt_tokens))
        # A subset of prompt tokens; the hit rate is cached_prompt / prompt.
        TOKENS.labels(token_type="cached_prompt").inc(max(0, cached_tokens))
        TOKENS.labels(token_type="completion").inc(max(0, completion_tokens))

    def record_latency(self, seconds, status):
        LATENCY.labels(status=status).observe(seconds)
