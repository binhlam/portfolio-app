"""Per-request values shared between inbound and outbound adapters, without touching use cases."""

from contextvars import ContextVar

# The visitor's chat session: a random ID the browser keeps for one tab visit. Observability uses it
# to group several questions into one Langfuse session; it is never an identity or tracking cookie.
chat_session: ContextVar[str | None] = ContextVar("chat_session", default=None)
