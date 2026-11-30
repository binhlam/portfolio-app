# Portfolio

This repository is the local portfolio and one-scenario MCP demo described in `docs/decisions.md`. Use that scope and the current code as the starting point for future work.

- Preserve React + TypeScript + Vite + Ant Design and Python + FastAPI + FastMCP + PostgreSQL unless the user requests a change.
- Keep domain/application code framework-independent. Ports belong inside; SDK, HTTP, protocol, and persistence details belong in adapters. The composition root wires them together.
- Use the database as the runtime project source. Migrations and curated seeding are explicit operations, never startup side effects.
- Keep the API key and connection credentials in ignored local configuration. Do not put secrets in frontend variables, responses, traces, logs, fixtures, or Git.
- Portfolio claims must be backed by the author's private provenance record (kept outside this repository) or new user-confirmed evidence. Preserve academic/team context and do not invent metrics, specific AWS services, original publication dates, or personal contribution details.
- Test architecture boundaries, changed use-case behavior, integrations, and critical UI interactions as appropriate. Distinguish fixture-based tests from live Gemini verification.
- Keep local preview and data intact during edits. Public hosting, remote Git publication, or expansion into multiple tools/projects is a separate user request.
- Discuss implementation in clear English, following the user's preference in the original brainstorming.

