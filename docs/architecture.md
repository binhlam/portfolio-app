# Architecture

## Dependency direction

```mermaid
flowchart TB
    HTTP[FastAPI REST adapter] --> USE[Application use cases]
    MCP[FastMCP tool adapter] --> USE
    USE --> PORTS[Application ports]
    USE --> DOMAIN[Plain Python entities]
    DB[PostgreSQL repository adapter] -. implements .-> PORTS
    AI[Claude adapter] -. implements .-> PORTS
    CLIENT[MCP client adapter] -. implements .-> PORTS
    ROOT[Composition root] --> HTTP
    ROOT --> MCP
    ROOT --> DB
    ROOT --> AI
    ROOT --> CLIENT
```

The domain and application layers import only the standard library and inner project layers. An AST-based architecture test enforces that direction. SQLAlchemy records are separate from the domain entity. HTTP and MCP reuse the same `GetProject` instance. Each persistence operation opens and closes its own asynchronous session.

## Historical single-project question flow

```mermaid
sequenceDiagram
    actor Visitor
    participant UI as React
    participant API as AnswerProjectQuestion
    participant CLIENT as MCP client
    participant MODEL as Model provider
    participant MCP as FastMCP server
    participant USE as GetProject
    participant DB as PostgreSQL adapter
    Visitor->>UI: What did Binh build in this project?
    UI->>API: POST /api/chat (question, selected project ID)
    API->>CLIENT: Discover tools
    CLIENT->>MCP: tools/list
    MCP-->>API: get_project definition and schema
    API->>MODEL: Question, ID, policy, tool definition
    MODEL-->>API: Structured function call
    API->>API: Enforce one allowed tool and exact selected ID
    API->>CLIENT: Call tool
    CLIENT->>MCP: tools/call
    MCP->>USE: execute(project_id)
    USE->>DB: repository.get(project_id)
    DB-->>API: Curated project record through MCP
    API->>MODEL: Original model response plus tool result
    MODEL-->>API: Answer grounded in record
    API-->>UI: Answer, project source, actual trace
```

The model adapter (Claude, `backend/app/adapters/outbound/ai/claude.py`) never executes tools itself, so the application owns validation and MCP execution. It replays the full assistant response, including thinking blocks and call IDs, when returning results; when the Admin Agent fails over to another model, that model receives the same history, and the API leaves out the thinking blocks it cannot read. When the API itself falls back to another model inside one response, the thinking and tool calls written before the switch are dropped and no tool runs for them. The application rejects unknown tool names, extra arguments, alternate project IDs, multiple calls, and mismatched returned IDs. A no-tool response becomes a fixed supported-scope explanation rather than an ungrounded portfolio answer.

The trace includes public tool data, not credentials, raw provider errors, hidden model reasoning, or private CV files. It is created from executed operations; mocked traces exist only in tests. Elapsed times are cumulative from the start of a chat request.

## Current admin preparation and approval

The [admin workspace contract](admin-review-workspace.md) is the current design for admin capabilities. The older single-project sequence above describes the original public-assistant milestone; the public tool inventory now also includes profile/search/skill evidence as documented in MCP knowledge notes.

```mermaid
sequenceDiagram
    actor Admin
    participant UI as Review workspace and chat
    participant Agent as Preparation use case
    participant MCP as Private FastMCP tools
    participant Store as PostgreSQL proposal store
    participant Effects as Approved effect dispatcher
    Admin->>UI: Request or refine an edit
    UI->>Agent: Command and proposal revision
    Agent->>MCP: Read and prepare candidate
    MCP-->>Agent: Candidate result, no live write
    Agent->>Store: Save private proposal revision
    Agent-->>UI: Render draft
    Admin->>UI: Approve exact revision
    UI->>Store: Authenticated revision, digest and idempotency key
    Store->>Store: Validate snapshots, atomically apply content and queue effects
    Store->>Effects: Dispatch approved queued effects
    Effects-->>UI: Recorded result or uncertain outcome
    UI->>UI: Refresh affected views
```

The application layer depends on the proposal store port. The PostgreSQL adapter owns locking and transactions; the HTTP adapter authenticates human decisions. The model receives preparation tools only. Session and proposal state are shared across workers, and external AWS work is outside content transactions.

## Runtime boundaries

- The runtime role requires only the named-table privileges described by `backend/scripts/grant_runtime_access.py`; migration/seed ownership remains separate. The public retrieval tools remain read-only.
- Routes return structured errors for missing records, invalid input, unavailable database, missing key, quota, provider failure, and timeouts.
- Chat answers come from a generative model. The prompt and bounded retrieval reduce unsupported claims but do not constitute proof of factual correctness; review the answer against the visible project source.
- Browsing never invokes the model. No model is self-hosted.
- The backend is bound to loopback; the Vite proxy gives the frontend same-origin API access.

Implementation references: [FastMCP with FastAPI](https://gofastmcp.com/integrations/fastapi), [FastMCP client transports](https://gofastmcp.com/clients/client), [Claude tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview), [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python), [Ant Design theming](https://ant.design/docs/react/customize-theme/).

