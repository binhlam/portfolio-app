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

## Decision records from 2026-12-03 onward

Entries below this line use one format, so that a reader can tell who took a decision and whether the author has confirmed it:

```
## <date> — <the decision in one line>
- Decided by: author | agent
- Status: accepted | needs review | superseded by <entry>
- Context: what forced a choice
- Decision: what was chosen
- Alternatives: what was not chosen, and why
- Consequence: what this makes harder or what to watch
```

An agent records every choice it made without the author as `needs review`. The author changes the status to `accepted` or asks for a change; a decision is never rewritten later, it is superseded by a new entry.

## 2026-12-03 — Which Claude model takes the place of each Gemini model
- Decided by: agent
- Status: accepted (the author confirmed the mapping before implementation)
- Context: the provider change needed a model for each role, and the two providers' model lines do not correspond one to one.
- Decision: match by the role and price tier of the model that was replaced. Visitor chat: Sonnet 5.5 at low effort, then Haiku 5.5. Admin Agent and CV parser: Sonnet 5.5, then Sonnet 5.
- Alternatives: the strongest model everywhere (several times the cost for a portfolio chat with one tool); Haiku first for visitors (cheaper, but the answer quality of the first model is what a visitor sees).
- Consequence: the mapping rests on price and role, not on a measurement. The visitor evaluation has to be run against the live models before the order is treated as settled.

## 2026-12-03 — The SDK's own retries are off; the adapter retries once
- Decided by: agent
- Status: needs review
- Context: the model chain already moves to the next model on a retryable error. With the SDK's default retries on top, one visitor question could wait through several hidden attempts per model before the fallback starts.
- Decision: `max_retries=0` in the SDK client. The adapter repeats a request once, and only for a server-side error whose suggested wait is at most one second; every other retryable error goes straight to the next model.
- Alternatives: keep the SDK default (simpler, slower failover, the trace shows one call where several happened); no retry at all (a single transient error would always cost a model switch).
- Consequence: rate-limit errors are never retried on the same model. Under a sustained rate limit the chain ends on the last model and the visitor sees the busy message.

## 2026-12-03 — The history is sent unchanged when the Admin Agent changes model
- Decided by: agent
- Status: needs review
- Context: a thinking block can only be read by some models. The first implementation removed thinking blocks after a failover; the code review pointed to the API guidance, which says the opposite.
- Decision: earlier turns are sent back exactly as received, also to another model. The API leaves out the thinking blocks that model cannot read. The agent keeps using the model that answered. One exception follows the API contract: after a fallback inside a single response, the thinking and tool calls written before the `fallback` block are dropped and no tool runs for them.
- Alternatives: remove thinking blocks on a switch (an edited history can be rejected, and the reasoning is lost when the conversation returns to the first model); restart the conversation on the new model (loses tool results already gathered).
- Consequence: confirmed live on 2026-12-03: after a failed first model, Sonnet 5 and Haiku 5.5 each accepted the unchanged history of Sonnet 5.5, thinking block included.

## 2026-12-03 — A deployment stops before the build when no model key is available
- Decided by: agent
- Status: needs review
- Context: the key now reaches the host through the deployment. A release without a key would start and answer every chat question with an error.
- Decision: the deployment checks for a key before the host's checkout moves, and `sync-ai-env.sh` runs before the build; both stop with an error when neither the GitHub secret nor the host's `.env` has a key. The checkout and the running containers are not touched.
- Alternatives: deploy anyway and rely on `/api/health` (the site would be up with a broken chat); make the key optional in production (hides a configuration error).
- Consequence: a missing secret blocks every release, also one that has nothing to do with the model, until the author sets it.

## 2026-12-03 — The task inbox and the session state are published in the public mirror
- Decided by: author
- Status: accepted
- Context: `main` is published as a filtered public mirror. The agent had proposed to leave `TASKS.md`, `docs/process/STATE.md` and `docs/process/BLOCKED.md` out of it, because they are working notes.
- Decision: all three files are published, together with the process description, the skills and the reviewer agent. The process is shown as it is used.
- Alternatives: leave the three files out (hides unfinished notes, but also the evidence that the process is followed, and leaves dead links in the mirror).
- Consequence: these files are public text. Nothing private goes into them: no host name, no key or account detail, no employer or third-party name, no personal data. Pull request and issue numbers in them refer to the private repository.

## 2026-12-03 — CLAUDE.md is the only rules file; AGENTS.md is removed
- Decided by: author
- Status: accepted
- Context: the repository had its rules in `AGENTS.md`, and a `CLAUDE.md` that only pointed to it. All work is done with one coding agent, which reads `CLAUDE.md`.
- Decision: the rules and the process summary are in `CLAUDE.md`; `AGENTS.md` is deleted.
- Alternatives: keep `AGENTS.md` as a one-line pointer for other tools (keeps a file for tools that are not in use).
- Consequence: a tool that reads only `AGENTS.md` finds no rules. If one is adopted, a pointer file brings them back.

## 2026-12-03 — No script that copies a key is committed
- Decided by: author
- Status: accepted
- Context: the provider change added a helper that read the model key from the local `.env` and set the GitHub secret. It contained no key, but it was code whose purpose is to move one.
- Decision: such helpers are not committed. The helper was removed before the merge; the author sets the secret with `gh secret set ANTHROPIC_API_KEY`. A local copy may stay in the ignored `.local/` folder.
- Alternatives: keep the helper in the repository (one command for a rotation, but key-moving code in a repository that is mirrored publicly).
- Consequence: `.github/scripts/sync-ai-env.sh` stays, because the deployment cannot write the host's settings without it; it receives the key on standard input and holds none.

## 2026-12-03 — A confirmed draft becomes issues directly; TASKS.md is an inbox that empties
- Decided by: author, on the agent's proposal
- Status: accepted
- Context: the first version had the author write every task into `TASKS.md` and kept a list of filed tasks there. The author asked how the file should behave over days (append, clear, or one file per day), and described the wanted flow: say the work in natural language, get a draft of the items back, confirm, then have a developer agent do it.
- Decision: the assistant restates a request as a draft of items; after the author's confirmation it creates the GitHub issues itself and labels them `agent-ready`. `TASKS.md` stays only as a hand-written inbox: the next session files each line as an issue and deletes it. The developer role is defined in `.claude/agents/developer.md`.
- Alternatives: one task file per day (repeats what an issue already records, and a task that outlives its day has no clear home); the assistant writes confirmed items into `TASKS.md` and the developer files them (two rewordings of the author's request instead of one, and a file change that needs a commit although the agent cannot push to `main`).
- Consequence: the backlog is only in GitHub. A hand-written line is still filed without `agent-ready`, because nobody confirmed the agent's reading of it.
