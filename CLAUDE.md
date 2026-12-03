# Portfolio

This repository is the local portfolio and one-scenario MCP demo described in `docs/decisions.md`. Use that scope and the current code as the starting point for future work.

- Preserve React + TypeScript + Vite + Ant Design and Python + FastAPI + FastMCP + PostgreSQL unless the user requests a change.
- Keep domain/application code framework-independent. Ports belong inside; SDK, HTTP, protocol, and persistence details belong in adapters. The composition root wires them together.
- Use the database as the runtime project source. Migrations and curated seeding are explicit operations, never startup side effects.
- Keep the API key and connection credentials in ignored local configuration. Do not put secrets in frontend variables, responses, traces, logs, fixtures, or Git.
- Portfolio claims must be backed by the author's private provenance record (kept outside this repository) or new user-confirmed evidence. Preserve academic/team context and do not invent metrics, specific AWS services, original publication dates, or personal contribution details.
- Test architecture boundaries, changed use-case behavior, integrations, and critical UI interactions as appropriate. Distinguish fixture-based tests from live Claude verification.
- Keep local preview and data intact during edits. Public hosting, remote Git publication, or expansion into multiple tools/projects is a separate user request.
- Discuss implementation in clear English, following the user's preference in the original brainstorming.

## Working process

Work in this repository follows [docs/process/README.md](docs/process/README.md). In short:

- Start a session with the skill `start-session` and close a piece of work with `finish-work`. State is read from `docs/process/STATE.md` and GitHub, not from an earlier conversation.
- A new request is first restated as a draft of work items and confirmed by the author; the confirmed items become GitHub issues labeled `agent-ready`. Only such issues are worked on. `TASKS.md` is a hand-written inbox that the next session files and empties; an agent's own suggestions get the label `agent-proposed` and wait.
- The developer role for one issue is defined in `.claude/agents/developer.md`.
- One branch and one pull request per issue, with `Closes #N`, built in its own worktree under `.worktrees/`; the root checkout stays on `main` and clean. At most two pull requests and two worktrees are open; a worktree is removed once its pull request is merged and verified in production. The agent never merges, deploys or pushes to `main` or `production`.
- Before a pull request: `scripts/check.sh` passes and the `code-reviewer` agent has reviewed the diff. The pull request is written as [docs/process/pull-requests.md](docs/process/pull-requests.md) describes: title, sections of the description, verification claims and the image.
- A choice made without the author is recorded in `docs/decisions.md` with status `needs review`. A question without a safe default goes into `docs/process/BLOCKED.md`.
- No script that copies, uploads or prints a key is committed to this repository; a helper of that kind stays in the ignored `.local/` folder. The deployment step `.github/scripts/sync-ai-env.sh` is the one exception: it runs on the host, receives the key on standard input and contains none.
- The agent never reads, types or moves a key, password or token. [docs/runbook.md](docs/runbook.md) has the commands the author runs for those steps.
- A pull request that changes `backend/` or `frontend/` updates `docs/process/STATE.md`; CI checks this.
