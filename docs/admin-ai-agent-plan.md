> Implementation update — 2026-10-19: the private draft/review/approval workflow supersedes immediate execution in this historical plan. See [current implementation and verification](admin-review-workspace.md).

# Technical Specification: Autonomous Admin AI Agent

> Provider note (2026-12-03): this dated record describes the Google Gemini adapter the project used at the time. That adapter was removed and the application now calls the Claude API; see [decisions](decisions.md). The text below is kept unchanged as a record.

- **Document Version**: 3.1 (Industry Standard: Autonomous Agent Pattern, OpenTelemetry Observability & 1-Session Sprint)
- **Target Application**: Portfolio CMS & Admin Platform (`https://portfolio.lbapps.dev/admin`)
- **Core Technology Stack**: 
  - **Reasoning Engine**: Google Gemini API (Flash Family — Multi-turn Tool Calling)
  - **Protocol Standard**: Model Context Protocol (FastMCP)
  - **Cloud Integrations (AWS `eu-central-1`)**: Amazon S3 (Media Storage), Amazon CloudFront (CDN), Amazon SNS (Release & Audit Alerts)
  - **Observability Standard**: OpenTelemetry (OTel) GenAI Semantic Conventions (v1.27+)
  - **Telemetry Pipeline**: CloudWatch Logs (Structured JSON) + Prometheus (`/metrics`) + Grafana (`https://grafana.lbapps.dev`)
  - **Application Runtime**: FastAPI Clean Architecture (Python 3.12, PostgreSQL 16) + React (TypeScript, Ant Design)
- **Execution Target**: **Single Fast-Track Engineering Session (4.5 Hours)**

---

## 1. Executive Summary & Naming Rationale

### 1.1. Why "Admin Agent" instead of "Copilot"?
In modern AI engineering terminology:
- **"Copilot"** (popularized by Microsoft/GitHub) implies a *passive assistant* that suggests completions or answers read-only queries while the human drives all operations.
- **"AI Agent"** (standardized by Anthropic, Google DeepMind, and AWS Bedrock) designates an *active, autonomous system* operating on the **ReAct (Reasoning + Acting)** pattern. It receives a natural language objective, plans execution steps, and calls typed tools to mutate real-world system state.

Because this system autonomously uploads media to **Amazon S3**, triggers **Amazon SNS** email notifications, and mutates **PostgreSQL** records through **FastMCP**, **`Autonomous Admin Agent`** is the technically precise, industry-standard title.

### 1.2. Core Objective
Empower the administrator to manage the portfolio platform conversationally through an in-app AI Agent embedded into `/admin`.

The Admin Agent autonomously:
1. Parses natural language intent.
2. Plans and executes a sequence of tools via **FastMCP**.
3. Interacts with **AWS S3 & CloudFront** for automatic asset upload & CDN URL resolution.
4. Publishes real-time operational alerts to the admin's email via **AWS SNS**.
5. Emits granular OpenTelemetry telemetry: raw user command, reasoning thoughts, tool calls, argument payloads, execution status, token usage, and latency to **CloudWatch Logs** and **Prometheus/Grafana**.

---

## 2. End-to-End System Architecture

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'flowchart': {'nodeSpacing': 35, 'rankSpacing': 45}}}%%
flowchart TD
    User["Admin User (Chatbox in /admin)"]
    
    subgraph Frontend["React Admin UI (/admin)"]
        Drawer["Admin Agent Drawer\n• Streaming Chat\n• Collapsible Execution Trace\n• Reference Code Toast on Error"]
    end

    subgraph Backend["Private-Core-Server (10.0.134.244)"]
        Route["POST /api/admin/agent/chat\n(Google OAuth Session Guarded)"]
        Orchestrator["Admin Agent Orchestrator\n(AdminAgentUseCase / ReAct Engine)"]
        
        subgraph ToolSuite["FastMCP Admin Tools"]
            ToolCMS["CMS Tools:\n• create_draft_project\n• toggle_archive_project"]
            ToolS3["upload_media_to_s3\n(S3 + CloudFront CDN)"]
            ToolSNS["send_admin_alert\n(AWS SNS Publish)"]
        end
        
        DB[("PostgreSQL 16\n(Session-isolated Transactions)")]
    end

    subgraph Cognitive["Cognitive Reasoning"]
        Gemini["Google Gemini Flash\n(Tool Calling & Intent Synthesis)"]
    end

    subgraph Observability["Enterprise Telemetry & Observability"]
        CW["CloudWatch Logs (/portfolio/production)\n• Stream: admin-agent\n• OTel GenAI Structured JSON"]
        Prom["Prometheus (/metrics)\n• Counters, Gauges, Latency Histogram"]
        Graf["Central Grafana Hub\n(https://grafana.lbapps.dev)"]
    end

    User --> Drawer --> Route --> Orchestrator
    Orchestrator <-->|"Reasoning & Tool Schema"| Gemini
    Orchestrator --> ToolSuite
    ToolCMS --> DB
    ToolS3 --> S3[("Amazon S3 Bucket")] --> CF["CloudFront CDN (cdn.lbapps.dev)"]
    ToolSNS --> SNS["Amazon SNS (portfolio-deploy-alerts)"]
    
    Orchestrator -.->|"OTel JSON Trace"| CW
    Orchestrator -.->|"Increment Metrics"| Prom --> Graf
```

---

## 3. Deep Observability & Incident Triage Specification

### 3.1. OpenTelemetry (OTel) GenAI Structured Logging Standard
All Agent decisions are serialized into a single, compact JSON line matching the **OpenTelemetry Semantic Conventions for GenAI** and streamed to AWS CloudWatch Logs:

```json
{
  "timestamp": "2026-10-18T18:30:15Z",
  "event": "admin_agent_execution",
  "trace_id": "agent-trace-e4d3-4f91",
  "user_email": "ltb0374@gmail.com",
  "raw_user_command": "Archive Tiki Odoo 7, draft a new project 'FastAPI MCP' with this diagram URL, and email me",
  "gen_ai": {
    "system": "gemini",
    "request.model": "gemini-2.0-flash",
    "usage.prompt_tokens": 520,
    "usage.completion_tokens": 140,
    "usage.total_tokens": 660
  },
  "iterations": [
    {
      "step": 1,
      "thought": "User requested archiving Tiki Odoo 7. Invoking toggle_archive_project with slug 'tiki-warehouse-operations'.",
      "tool_call": {
        "id": "call-1",
        "name": "toggle_archive_project",
        "arguments": { "project_id": "tiki-warehouse-operations", "is_archived": true }
      },
      "tool_result": { "status": "success", "project_id": "tiki-warehouse-operations", "is_archived": true },
      "duration_ms": 42
    },
    {
      "step": 2,
      "thought": "Uploading provided architecture diagram to S3.",
      "tool_call": {
        "id": "call-2",
        "name": "upload_media_to_s3",
        "arguments": { "source_url": "https://example.com/arch.png", "filename": "fastapi-mcp-arch.png" }
      },
      "tool_result": { "status": "uploaded", "cdn_url": "https://cdn.lbapps.dev/images/fastapi-mcp-arch.png" },
      "duration_ms": 310
    },
    {
      "step": 3,
      "thought": "Creating project draft with embedded CDN image.",
      "tool_call": {
        "id": "call-3",
        "name": "create_draft_project",
        "arguments": {
          "id": "fastapi-clean-architecture-mcp",
          "title": "FastAPI Clean Architecture with FastMCP",
          "category": "Backend Architecture",
          "summary": "Building enterprise AI agent interfaces with FastMCP.",
          "body_html": "<figure><a href='https://cdn.lbapps.dev/images/fastapi-mcp-arch.png' target='_blank'><img src='https://cdn.lbapps.dev/images/fastapi-mcp-arch.png'/></a></figure>",
          "technologies": ["Python", "FastAPI", "FastMCP", "Docker"]
        }
      },
      "tool_result": { "status": "created", "project_id": "fastapi-clean-architecture-mcp" },
      "duration_ms": 55
    },
    {
      "step": 4,
      "thought": "Publishing execution summary via AWS SNS.",
      "tool_call": {
        "id": "call-4",
        "name": "send_admin_alert",
        "arguments": {
          "subject": "[Portfolio Admin Agent] Project Draft Created & Archived",
          "message": "Archived tiki-warehouse-operations. Created draft fastapi-clean-architecture-mcp."
        }
      },
      "tool_result": { "status": "delivered", "message_id": "msg-88992" },
      "duration_ms": 115
    }
  ],
  "total_latency_ms": 1420,
  "status": "success"
}
```

### 3.2. Two-Tier Incident Triage & Error Handling

```mermaid
%%{init: {'themeVariables': {'fontSize': '15px'}, 'flowchart': {'nodeSpacing': 30, 'rankSpacing': 40}}}%%
flowchart TD
    Error["Agent encounters Tool Exception / Timeout / API Error"]
    
    subgraph Tier1["Tier 1: Frontend Reference Code (Stripe / AWS Pattern)"]
        Resp["Backend catches error and returns:\n{ 'error': 'Failed to upload image', 'trace_id': 'agent-trace-e4d3-4f91' }"]
        Toast["Frontend renders Error Alert:\n'Reference ID: agent-trace-e4d3-4f91 [Copy]'\n(Visible on screenshots)"]
    end

    subgraph Tier2["Tier 2: Backend Context Fallback (Zero Information Loss)"]
        LogEntry["CloudWatch Log automatically contains:\n• user_email: ltb0374@gmail.com\n• timestamp: 2026-10-18T18:30:15Z\n• status: 'error'"]
    end

    subgraph Query["CloudWatch Logs Insights Resolution"]
        DirectSearch["Query by Reference Code:\nfilter trace_id = 'agent-trace-e4d3-4f91'"]
        FallbackSearch["Fallback Query by User + Window:\nfilter user_email = '...' and @timestamp between (...)"]
    end

    Error --> Resp --> Toast --> DirectSearch
    Error --> LogEntry --> FallbackSearch
```

#### CloudWatch Query Catalog
Engineers query these traces directly in **CloudWatch Logs Insights**:

- **Lookup by Reference ID (`trace_id`)**:
  ```sql
  fields @timestamp, @message
  | filter trace_id = "agent-trace-e4d3-4f91"
  ```

- **Fallback Lookup by User Email & Time Window** *(When user crops screenshot)*:
  ```sql
  fields @timestamp, trace_id, user_email, raw_user_command, iterations.error_message
  | filter status = "error" and user_email = "ltb0374@gmail.com"
  | filter @timestamp >= 2026-10-18T18:25:00Z and @timestamp <= 2026-10-18T18:35:00Z
  ```

- **Audit Failed Tool Invocations Across All Runs**:
  ```sql
  fields @timestamp, trace_id, iterations.tool_call.name, iterations.error_message
  | filter status = "error"
  | limit 50
  ```

- **Token Cost & High-Usage Query**:
  ```sql
  fields @timestamp, raw_user_command, gen_ai.usage.total_tokens, total_latency_ms
  | filter gen_ai.usage.total_tokens > 1000
  | sort gen_ai.usage.total_tokens desc
  | limit 20
  ```

---

## 4. Prometheus Metrics & Grafana Dashboard

Registered in `backend/app/main.py` via `prometheus_client`:

```python
from prometheus_client import Counter, Histogram

ADMIN_AGENT_COMMANDS_TOTAL = Counter(
    "admin_agent_commands_total",
    "Total natural language commands received by Admin Agent",
    ["status"],  # "success" | "failure"
)

ADMIN_AGENT_TOOL_CALLS_TOTAL = Counter(
    "admin_agent_tool_calls_total",
    "Total tool calls executed by Admin Agent",
    ["tool_name", "status"],  # tool_name, "success" | "failure"
)

ADMIN_AGENT_TOKENS_TOTAL = Counter(
    "admin_agent_tokens_total",
    "Total tokens consumed by Admin Agent",
    ["token_type"],  # "prompt" | "completion"
)

ADMIN_AGENT_LATENCY_SECONDS = Histogram(
    "admin_agent_latency_seconds",
    "End-to-end Admin Agent execution latency in seconds",
    ["status"],
    buckets=[0.5, 1.0, 2.0, 5.0, 10.0],
)
```

### Grafana Dashboard Panel Layout (`portfolio-central-hub`)
A dedicated row **"Admin AI Agent Operations"** is added to `/opt/Portfolio/infra/monitoring/grafana/provisioning/dashboards/portfolio-overview.json`:
1. **Stat Panel**: `Agent Commands & Success Rate %` (Green $\ge 95\%$, Red $< 90\%$).
2. **Bar Gauge**: `Tool Invocations by Tool Name` (Visualizes distribution of S3, SNS, Archive, Draft tools).
3. **Time Series Graph**: `Token Consumption (Prompt vs. Completion)`.
4. **Gauge / Heatmap**: `p95 Response Latency (seconds)`.

---

## 5. FastMCP Tool Suite Specification

All tools are defined in `backend/app/adapters/inbound/mcp/admin_agent_tools.py` using strict Pydantic inputs and dependency-injected ports.

### 1. `create_draft_project`
- **Description**: Creates a new project in `is_draft = True` status.
- **Inputs**:
  - `id` (`str`): Slug identifier (e.g. `fastapi-clean-architecture-mcp`).
  - `title` (`str`): Project display title.
  - `category` (`str`): Target category.
  - `summary` (`str`): 1–2 sentence overview.
  - `body_html` (`str`): Full article body with embedded CDN images.
  - `technologies` (`list[str]`): Associated tech stack tags.

### 2. `toggle_archive_project`
- **Description**: Archives or restores an existing project.
- **Inputs**:
  - `project_id` (`str`): Target project slug.
  - `is_archived` (`bool`): `True` to hide, `False` to restore.

### 3. `upload_media_to_s3` (AWS S3 + CloudFront Tool)
- **Description**: Downloads an image from an external URL or buffer, uploads it to S3 (`portfolio-media-123456789012`), and returns the edge-cached CloudFront CDN URL.
- **Inputs**:
  - `source_url` (`str`): Remote image URL.
  - `filename` (`str`): Target filename (e.g., `fastapi-arch.png`).
- **Returns**: `{"cdn_url": "https://cdn.lbapps.dev/images/filename", "status": "uploaded"}`.

### 4. `send_admin_alert` (AWS SNS Tool)
- **Description**: Dispatches an operational alert email to the site owner via Amazon SNS (`arn:aws:sns:eu-central-1:123456789012:portfolio-deploy-alerts`).
- **Inputs**:
  - `subject` (`str`): Subject line (ASCII, $\le 100$ characters).
  - `message` (`str`): Markdown/plain text alert summary.
- **Returns**: `{"status": "delivered", "message_id": "..."}`.

---

## 6. Fast-Track 1-Session Sprint (4.5 Hours)

| Timeline | Phase | Detailed Tasks |
| :--- | :--- | :--- |
| **0:00 - 1:00** | **Backend Tools & AWS Adapters** | Implement `admin_agent_tools.py` on FastMCP: `create_draft_project`, `toggle_archive_project`, `upload_media_to_s3`, `send_admin_alert`. |
| **1:00 - 2:00** | **Agent Orchestrator & Observability** | Build `AdminAgentUseCase` with Gemini Flash ReAct loop. Instrument structured CloudWatch JSON logging + 4 Prometheus metrics. Expose `POST /api/admin/agent/chat`. |
| **2:00 - 3:00** | **Frontend Admin Agent UI** | Build slide-out Drawer in `AdminLayout.tsx` with chat input, message history, collapsible execution trace viewer, and Reference ID toast on error. |
| **3:00 - 3:45** | **Grafana Panels & Automated Testing** | Add Agent row to Grafana provisioning dashboard. Run backend pytest and frontend vitest. |
| **3:45 - 4:30** | **Production Deploy & Live Verification** | Merge PR to `main` $\rightarrow$ automated SSH ProxyJump deployment $\rightarrow$ Live test in `/admin`: create draft + upload image to S3 + receive SNS email alert + verify Grafana metrics. |

---

## 7. Verification & Definition of Done

1. **Autonomous Execution**: Entering `"Archive tiki-warehouse-operations, draft a new project 'FastAPI MCP' with diagram, and email me"` executes all steps autonomously without manual navigation.
2. **S3 & CDN Integrity**: Ingested diagram loads with `HTTP 200` from `https://cdn.lbapps.dev/images/...`.
3. **AWS SNS Alert Received**: Email notification arrives in the administrator inbox from `no-reply@sns.amazonaws.com`.
4. **CloudWatch Tracing Verified**: JSON trace entry conforming to OpenTelemetry GenAI schema queryable in CloudWatch Logs Insights.
5. **Incident Triage Verified**: Triggering an intentional error (e.g. invalid slug) displays `Reference Code: agent-trace-xxxx [Copy]` on the frontend and matches the CloudWatch log trace within 1 second.
6. **Grafana Dashboards Active**: Metrics for commands, tool calls, tokens, and latency render live on `https://grafana.lbapps.dev`.

---

## 8. Next-Gen Copilot UX Architecture: Split-Screen Canvas & Review Wizard

To deliver an enterprise-grade AI Copilot experience matching modern platforms (such as Employment Hero and Notion AI), the user interaction model transitions from a transient modal drawer into a **Split-Screen Workspace**:

```
+----------------------------------------------------------------------------------------------------+
|  PORTFOLIO ADMIN HUB                                                                               |
+-------------------+---------------------------------------------------+----------------------------+
|  Navigation       |  Main Interactive Canvas / Review Wizard          |  Admin Copilot Pane (380px)|
|                   |                                                   |                            |
|  • Dashboard      |  ┌──────────────────────────────────────────────┐ |  Hello, Thai Binh Lam      |
|  • Projects (CMS) |  │ [Drafting] FastMCP Agent Architecture    [✓] │ |                            |
|  • Diagrams       |  │ Status: Inactive Draft        [Save] [Cancel]│ |  👤 User:                  |
|  • Profile        |  ├──────────────────────────────────────────────┤ |  Analyze this document and |
|  • Monitoring     |  │ Visual Preview | Metadata | Raw HTML         │ |  draft a portfolio post    |
|                   |  │                                              │ |  📎 techpack-pipeline.docx |
|                   |  │ # AI-Assisted Techpack Intake Pipeline       │ |                            |
|                   |  │ Category: Professional Project               │ |  🤖 Agent:                 |
|                   |  │                                              │ |  Analyzing Word document...|
|                   |  │ [What I worked on]                           │ |  Extracted 4 sections &    |
|                   |  │ Designed multi-stage ingestion pipeline...   │ |  1 architecture diagram.   |
|                   |  │                                              │ |  Draft opened in wizard!   |
|                   |  │ [Architecture Diagram Preview]               │ |                            |
|                   |  │ ┌──────────────────────────────────────────┐ │ |  [Thought & Tool Trace]    |
|                   |  │ │ https://cdn.lbapps.dev/images/pipeline.png│ │ |                            |
|                   |  │ └──────────────────────────────────────────┘ │ |  👤 User:                  |
|                   |  │                                              │ |  Make the summary shorter  |
|                   |  │ [What we produced]                           │ |                            |
|                   |  │ • 14 automated workflows                     │ |  [Ask me anything...     ] |
|                   |  └──────────────────────────────────────────────┘ |  [📎 Attach File]   [Send ➔]|
+-------------------+---------------------------------------------------+----------------------------+
```

### 8.1. Interaction Flow & State Machine

1. **Triggering the Copilot**:
   - Clicking **"Admin AI Agent"** in the sidebar or top bar transforms the layout into a 2-column split workspace: the main view (Project Management or Dashboard) on the left, and the persistent Copilot panel on the right.
2. **Drafting / Editing via Prompt or File Upload**:
   - The user asks: *"Draft a project for the Li & Fung PLM AI Pipeline using this attached Word doc"*.
   - The Agent extracts document structure, synthesizes a case study following the canonical portfolio format, and emits a `draft_wizard_open` event.
3. **Interactive Project Review Wizard**:
   - The left canvas smoothly mounts the **Project Review Wizard**:
     - **Live Article Preview**: Formatted exactly like the public portfolio view (headings, typography, callouts, CDN images).
     - **Metadata Controls**: Title, Slug, Category (`Academic project` vs `Professional project`), Tech Stack tags.
     - **Action Header**: Status badge (`Draft / Inactive`), `Approve & Publish` button, `Cancel / Reject` button.
4. **Conversational Refinement (Bi-Directional Sync)**:
   - The user can review the live preview on the left and converse with the Agent on the right:
     - *"Change category to Professional project and add Kafka to the technologies."*
     - *"Shorten the challenges section to two paragraphs."*
   - The Agent responds and updates the Wizard preview in real time without refreshing the page.
5. **Approval / Commitment**:
   - Once satisfied, clicking **Approve & Publish** (or telling the agent *"Approved, save it"*) commits the project to PostgreSQL and broadcasts an updated project list.

---

## 9. Multimodal Document Ingestion Pipeline

To allow drafting case studies directly from existing documentation, the Copilot chatbox accepts raw file attachments across common enterprise formats:

### 9.1. Supported Document Formats
| Format | Extension | Primary Parsing Strategy | Extracted Content |
| :--- | :--- | :--- | :--- |
| **Microsoft Word** | `.docx`, `.doc` | `python-docx` | Structured text, headings, bullet points, embedded tables. |
| **PDF Documents** | `.pdf` | Native Gemini Multimodal Document Parts (`application/pdf`) + `pypdf` fallback | Full layout-aware text, structural hierarchy, captions. |
| **Excel Spreadsheets**| `.xlsx`, `.xls` | `openpyxl` / `pandas` | Sheet names, tabular summaries, metric data. |
| **CSV Data** | `.csv` | Python `csv` parser / `pandas` | Tabular metrics, benchmark results, production logs. |

### 9.2. Clean Architecture Design for Document Processing

Following Clean Architecture principles:
- **Port (`application/ports/document_parser.py`)**:
  ```python
  class ParsedDocument(BaseModel):
      filename: str
      content_type: str
      extracted_text: str
      tables: list[list[str]] = []
      metadata: dict[str, Any] = {}

  class DocumentParserPort(Protocol):
      async def parse_document(self, file_bytes: bytes, filename: str, mime_type: str) -> ParsedDocument: ...
  ```
- **Adapter (`adapters/outbound/parsers/unified_document_parser.py`)**:
  - Handles parsing without leaking external libraries into the core domain.
- **Prompt Grounding with Portfolio Standards**:
  - The extracted document text is combined with the portfolio standard schema:
    - **Header**: Title, slug, category.
    - **Sections**:
      1. *What I worked on*
      2. *Project challenges*
      3. *How I addressed them* (with architecture diagram callout)
      4. *What we produced* (summary metrics table)
      5. *Key learnings & limitations*

---

## 10. Phase 2 Implementation Roadmap & Estimation

| Milestone | Deliverables | Estimated Time |
| :--- | :--- | :--- |
| **Milestone 1: Multimodal Document Ingestion** | • Add file upload endpoint `POST /api/admin/agent/upload-document`<br>• Implement `DocumentParserPort` and `UnifiedDocumentParser` for `.docx`, `.pdf`, `.xlsx`, `.csv`<br>• Update `AdminAgentUseCase` to ground reasoning with parsed document content. | **1.5 Hours** |
| **Milestone 2: Persistent Split-Screen Copilot** | • Refactor `AdminLayout.tsx` from overlay Drawer to flex/grid Split-Screen Copilot Sidebar.<br>• Implement drag-and-drop file attachment input in `AdminAgentDrawer.tsx`.<br>• Add Thinking animation indicator matching the design. | **1.5 Hours** |
| **Milestone 3: Interactive Project Review Wizard** | • Build `AdminProjectWizard.tsx` mounted in the main canvas.<br>• Support live article preview, metadata editor, and Approve/Reject action bar.<br>• Connect bi-directional WebSocket / SSE or event emitter between Copilot and Wizard. | **2.0 Hours** |
| **Milestone 4: End-to-End Integration & Polish** | • Test complete workflow: Upload `.docx` $\rightarrow$ Agent drafts post $\rightarrow$ Wizard displays preview $\rightarrow$ User refines via chat $\rightarrow$ Approve commits to PostgreSQL.<br>• Automated integration tests and regression verification. | **1.0 Hour** |
| **Total Phase 2 Estimate** | **Full Enterprise Copilot Experience** | **6.0 Hours** |

---

## 11. Implementation & Verification Status

- **Status**: Completed & Verified on branch `feat/admin-ai-agent` (Commit `261d56e`).
- **Backend Clean Architecture Compliance**: 
  - `test_architecture.py` verified with 0 AST layer boundary violations.
  - 80 automated tests passing across domain, application, and adapters.
- **Frontend Vitest Test Suite**:
  - 10 test suites (33 tests) passing with 100% green status.
  - Verified `AdminCopilotPane.test.tsx` (chat, file attachments, multipart upload, ReAct traces, draft preview triggers) and `AdminProjectWizard.test.tsx` (rendering, tab switching, human-in-the-loop approval, discard confirmation).
- **Runtime Docker Verification**:
  - `docker compose up -d --build backend frontend` successfully built and healthy on `localhost:80` and `localhost:8000`.
- **Git Hygiene**:
  - Local image and document upload directories (`frontend/public/images/`, `backend/data/uploads/`, `data/uploads/`) remain gitignored.

