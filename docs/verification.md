# Local verification — 28 September 2026

> Provider note (2026-12-03): this dated record describes the Google Gemini adapter the project used at the time. That adapter was removed and the application now calls the Claude API; see [decisions](decisions.md). The text below is kept unchanged as a record.

## Verified

- Backend suite: **35 tests passed**, including a dependency-direction check, use cases, invalid/out-of-scope tool requests, provider errors, MCP protocol behavior, HTTP validation, PostgreSQL repository access, read-only application privileges, and required model configuration with environment override precedence.
- Frontend suite: **6 tests passed**, covering submission, evidence link, actual trace rendering, provider failure and retry, missing setup, keyboard behavior, and HTTP errors. These are component tests using jsdom and controlled provider fixtures, not browser screenshot tests.
- Frontend: TypeScript check and production build passed.
- Live local HTTP: project list and detail read PostgreSQL; the real MCP HTTP client discovers exactly `get_project` and retrieves the same record as REST.
- Live error checks: unknown project → 404; blank question → 422; unrelated browser origin → 403; missing Gemini key → 503 with discovery/error trace.
- Database: `portfolio` exists, migration `0001` is applied, one curated record is seeded, and Alembic finds no model/schema drift.
- Dependencies: Python reports no broken requirements. Backend dependencies are pinned in `requirements.lock`; frontend dependencies in `package-lock.json`.
- Configuration: `.env`, the virtual environment, dependency directories, and generated output are ignored by Git. The local environment file uses owner-only permissions.

## Gemini configuration and remaining live verification

The user-provided key is saved in ignored `backend/.env` with owner-only permissions. Google accepted a model-list request and listed the configured `gemini-3.1-flash-lite` model with `generateContent` support. The restarted local API reports chat as configured.

Model selection now comes only from `GEMINI_MODEL` in the environment or `.env`. There is no hard-coded runtime fallback. Blank/missing model IDs fail settings validation, and a process environment value takes precedence over the file.

**The user approved the specific project-record payload and demo question, and the live test ran. It has not succeeded end to end.** Both HTTP smoke attempts passed the REST and real MCP retrieval checks, then received HTTP 502 from the local chat endpoint. A diagnostic call using the same question and configuration exposed Google's upstream HTTP 503 response: the configured model was experiencing high demand. Its trace ended at `discovery` and `error`, before model tool selection. No generated answer or successful `.local/live-demo.json` was produced. The configured model remains unchanged.

To retry later, run `backend/.venv/bin/python backend/scripts/smoke.py --live` from the repository root. On success this records model selection, MCP execution, the returned record, and the answer in `.local/live-demo.json`. Model discovery and working REST/MCP retrieval alone do not establish a successful model-driven flow.

No public deployment or remote Git push was performed. The visible preview is the local development server; the UI has responsive styles, but a browser-based visual review has not been performed.

