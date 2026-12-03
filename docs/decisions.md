# First local milestone: decisions from the brainstorming

Source: the author's brainstorming discussion on explaining MCP through a portfolio demo, reviewed on 28 September 2026. Current implementation request: create the project after reviewing that discussion.

## Accepted scope

- Repository: one local Git repository with frontend and backend.
- UI: React, TypeScript, Vite, Ant Design, custom CSS. The Medium screenshot informs whitespace, restrained green, thin rules, and typography. The later card-layout reference replaces the original horizontal article rows with a responsive project grid while preserving that visual theme. It is a visual reference; this is not a copy of Medium's proprietary fonts or source.
- Backend: Python, FastAPI, FastMCP, one process and one port. The MCP client lives in the backend; ordinary project browsing uses REST.
- Database: PostgreSQL, using the already available local installation. Lowercase `portfolio` avoids mixed-case SQL quoting. This supersedes the earlier JSON runtime storage proposal.
- Architecture: dependency inversion with framework-independent domain and application layers. The referenced `binhlam/todo` repository provides familiar route/service/repository separation; this project adds ports and dependency injection to avoid its concrete persistence imports in services.
- Model: hosted Google Gemini Flash family, model ID supplied only through `GEMINI_MODEL` in the environment or `.env`, key only in the backend. A local model or self-hosted inference is not part of this milestone.
- Content: one curated case study, AI Workflow for Data Dimensional Modeling on AWS.
- Chat: one scenario with flexible wording—what Binh built in the selected project. One tool: `get_project(project_id)`.
- Learning aid: an expandable actual execution trace with tool discovery, model selection, validated arguments, result, and elapsed time.
- Scope limitations: unsupported questions receive a capability limitation; missing project details must not become invented facts.
- Delivery: local implementation and demo, no hosting or remote publication.

## Earlier ideas that do not expand this milestone

The broader recruiter assistant, three case studies, portfolio search, profile lookup, job-description matching, multi-tool workflows, and remembered follow-up conversations were brainstorming options. The later instruction explicitly reduced the exercise to one question and one tool. PostgreSQL was subsequently requested and therefore replaces the earlier “database later” recommendation.

The chat panel can display several independent questions for convenient practice, but sends only the current question. It does not claim to maintain multi-turn context. The exact year is a project year, not an invented article publication date.

## Implementation choices within that scope

Inter and Source Serif 4 are locally bundled open-source fonts. Ant Design supplies controls and icons. Each reusable Ant Design project card has a text cover using the existing pale-green palette, followed by its category, title, summary, technologies, author/year, and case-study link. The grid accommodates up to three cards on wide screens and wraps to fewer columns as space narrows. The one-project content scope remains unchanged. The default chat MCP transport is in-process, while the same server is mounted at `/mcp/` for real HTTP protocol checks and other local clients. No Redis cache is necessary for one tool; discovery occurs per question and is visible in the trace.

The application permits at most one validated read-only call followed by one answer generation. Two concurrent questions are allowed, with provider and request timeouts. This intentionally bounded workflow is sufficient for the agreed learning scenario.

## Verification boundary

A frontend build, unit tests, and MCP/database checks establish the parts that do not require Gemini. They do not establish a live Gemini demo. The latter requires a usable key and quota, a real structured tool call, its MCP result, and a generated answer. The application never silently substitutes a canned response for a failed model request.



## 2026-10-19 — Admin proposals and explicit approval

Admin AI mutations now prepare private PostgreSQL proposals and use the same versioned approval boundary for projects, profile, dashboards, media and notifications. The model has preparation-only private FastMCP tools; approval is an authenticated UI action bound to the displayed revision and digest. Admin sessions persist across workers. External effects use a claimed outbox and uncertain outcomes are never replayed automatically. See [admin review workspace](admin-review-workspace.md) for capabilities, tests and rollout boundaries.

## 2026-12-03 — Claude replaces Gemini as the only model provider

The visitor chat, the Admin Agent and the CV parser call the Claude API. The Gemini adapters, the `google-genai` dependency and every `GEMINI_*` setting were removed, so the project depends on one provider and one key; a leftover `GEMINI_API_KEY` in an environment is read by no code. The ports and the composition root are unchanged, so another provider is a new outbound adapter. This supersedes the "hosted Google Gemini Flash family" choice of the first milestone above.

Models were matched to the role each Gemini model had, by tier and price rather than by benchmark: the visitor chat moved from Gemini Flash at low thinking with a Flash-Lite fallback to Claude Sonnet 5.5 at low effort with a Claude Haiku 5.5 fallback, and the Admin Agent and CV parser from Flash with an older Flash fallback to Sonnet 5.5 with a Sonnet 5 fallback. Each agent keeps its own ordered list (`VISITOR_ANTHROPIC_MODELS`, `ADMIN_ANTHROPIC_MODELS`, `ANTHROPIC_MODELS`) with an optional effort level per model. See [runtime configuration](runtime-configuration.md).

