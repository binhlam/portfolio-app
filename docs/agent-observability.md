# Agent observability (Langfuse)

Each AI request is recorded in [Langfuse Cloud](https://langfuse.com) (EU region) so the owner can review token use, cost, latency and tool calls per agent. Admin > **Agent Observability** opens the Langfuse project in a new tab; the Admin Agent can also navigate there, but it cannot read Langfuse data through chat.

[![Agent observability with Langfuse](architecture/portfolio-agent-observability.svg)](architecture/portfolio-agent-observability.png)

[Full-size image](architecture/portfolio-agent-observability.png) · [Editable source](architecture/portfolio-agent-observability.puml) · used in the portfolio post *Building My Portfolio, Part 4*.

## What is recorded

One trace per agent request, named and tagged by agent:

| Observation | Visitor chat (`visitor-chat`) | Admin Agent (`admin-agent`) |
|---|---|---|
| Trace input / output | Question / answer, as plain text so Sessions shows them as messages; the selected project is metadata | The owner's command / the agent's final reply; whether something was attached is metadata |
| Trace metadata | Answer status, number of sources | Number of steps and draft operations |
| Tool call (`tool`) | Tool name, arguments (search keywords, project IDs), error status | Tool name and error status only — arguments can hold draft text |
| Model call (`generation`) | Model, thinking level, token usage, latency, error status | Same |

**Sessions** group the requests of one conversation (Langfuse > Sessions):

- Visitor chat: the browser creates a random ID on the first question and keeps it in `sessionStorage`, so every question in one browser tab shares a session; closing the tab ends it. It is not a cookie, not tied to the IP or any identity, and sent only as `session_id` with chat questions (validated: 8–64 letters, digits, `-` or `_`). If storage is blocked, the ID lives in memory for the page.
- Admin Agent: the chat panel's `conversation_id` is the session, so one admin conversation is one session.

Never sent: system prompts, model thoughts, tool results, admin tool arguments, draft or document text, attachment content, IP addresses, credentials. The admin command is sent as typed, so text pasted into the Admin Agent chat leaves the server; attach documents instead of pasting private content. Each provider attempt is its own generation, so retries and model fallbacks are visible.

Token usage follows Langfuse's non-overlapping buckets: `input` (prompt tokens minus cached), `input_cached_tokens`, `output` (answer tokens) and `output_reasoning_tokens` (thinking tokens). Gemini bills thinking tokens as output.

The integration lives in `backend/app/adapters/outbound/observability/langfuse_observer.py`. It wraps the chat use case, the Admin Agent, the MCP tool gateways and the pinned Gemini model; application code does not import Langfuse. Without keys it is a no-op, and a Langfuse error never fails a request. The Claude provider path is not instrumented.

## Setup

1. Create a Langfuse Cloud account in the **EU** region (Hobby plan: free, 50,000 units per month, 30 days of data; one visitor question uses roughly 5–8 units).
2. Create a project, then **Settings > API Keys > Create new API keys**.
3. Add to the root `.env` (production: `/opt/Portfolio/.env`):

   ```dotenv
   LANGFUSE_PUBLIC_KEY=pk-lf-...
   LANGFUSE_SECRET_KEY=sk-lf-...
   LANGFUSE_BASE_URL=https://cloud.langfuse.com
   LANGFUSE_PROJECT_URL=https://cloud.langfuse.com/project/<project-id>
   ```

4. Recreate the backend: `docker compose -f docker-compose.prod.yml up -d --no-deps --force-recreate backend`.
5. Ask the visitor chat one question; a `visitor-chat` trace appears in Langfuse within a few seconds.

## Cost

Langfuse computes cost from token usage and its model price list. For a model it does not price yet (for example a new Gemini release), add it once in **Project Settings > Models**: match pattern such as `(?i)^gemini-3\.8-flash$`, and prices for `input`, `input_cached_tokens`, `output` and `output_reasoning_tokens` from the current [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing). Cost applies to new traces only.

## Privacy

The visitor chat notice states that questions and replies, without IP, are also sent to Langfuse (EU). Langfuse keeps them for the plan's retention period (30 days on Hobby). Remove both keys and recreate the backend to stop sending data.
