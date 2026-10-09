# Architecture

## Dependency direction

```mermaid
flowchart TB
    HTTP[FastAPI REST adapter] --> USE[Application use cases]
    MCP[FastMCP tool adapter] --> USE
    USE --> PORTS[Application ports]
    USE --> DOMAIN[Plain Python entities]
    DB[PostgreSQL repository adapter] -. implements .-> PORTS
    AI[Gemini adapter] -. implements .-> PORTS
    CLIENT[MCP client adapter] -. implements .-> PORTS
    ROOT[Composition root] --> HTTP
    ROOT --> MCP
    ROOT --> DB
    ROOT --> AI
    ROOT --> CLIENT
```

The domain and application layers import only the standard library and inner project layers. An AST-based architecture test enforces that direction. SQLAlchemy records are separate from the domain entity. HTTP and MCP reuse the same `GetProject` instance. Each persistence operation opens and closes its own asynchronous session.

## One real question

```mermaid
sequenceDiagram
    actor Visitor
    participant UI as React
    participant API as AnswerProjectQuestion
    participant CLIENT as MCP client
    participant MODEL as Gemini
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
    API->>MODEL: Original signed response plus tool result
    MODEL-->>API: Answer grounded in record
    API-->>UI: Answer, project source, actual trace
```

The Gemini adapter disables SDK automatic function execution so the application owns validation and MCP execution. It preserves the full model response, including thought signatures and call IDs, when returning results. The application rejects unknown tool names, extra arguments, alternate project IDs, multiple calls, and mismatched returned IDs. A no-tool response becomes a fixed supported-scope explanation rather than an ungrounded portfolio answer.

The trace includes public tool data, not credentials, raw provider errors, hidden model reasoning, or private CV files. It is created from executed operations; mocked traces exist only in tests. Elapsed times are cumulative from the start of a chat request.

## Runtime boundaries

- The PostgreSQL application role has SELECT privileges, separate from the migration/seed owner.
- Routes return structured errors for missing records, invalid input, unavailable database, missing key, quota, provider failure, and timeouts.
- Chat answers come from a generative model. The prompt and bounded retrieval reduce unsupported claims but do not constitute proof of factual correctness; review the answer against the visible project source.
- Browsing never invokes Gemini. No model is self-hosted.
- The backend is bound to loopback; the Vite proxy gives the frontend same-origin API access.

Implementation references: [FastMCP with FastAPI](https://gofastmcp.com/integrations/fastapi), [FastMCP client transports](https://gofastmcp.com/clients/client), [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling), [Google Gen AI Python SDK](https://github.com/googleapis/python-genai), [Ant Design theming](https://ant.design/docs/react/customize-theme/).

