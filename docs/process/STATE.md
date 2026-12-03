# State

The agent rewrites this page at the close of every session. It says what is true now; history is in Git and in the pull requests. Every claim names how it was verified: fixtures, live service, merged, or production.

## Last session: 2026-12-03

### Open pull requests

| Pull request | Branch | What it does | Verified | Waits for |
| --- | --- | --- | --- | --- |
| #58 | `feat/claude-provider-model-tiers` | All AI features call the Claude API; Gemini adapters, dependency and settings removed; the deployment writes the key to the host | Fixtures: 367 passed, 14 skipped (`pytest -m "not live"` on a throwaway PostgreSQL, migrations and seed applied). Not verified: any live Claude request, the deployment step on the host | Author: key steps in `BLOCKED.md`, then review and merge |
| process (this branch) | `feat/ai-development-process` | The working process: this page, the inbox, skills, reviewer agent, runbook, `scripts/check.sh`, the `process-check` CI job | `scripts/check.sh` passed locally; `check-state-updated.sh` run on real refs (fails without a STATE.md change, passes without code changes). The CI job itself has not run yet: CI starts only for pull requests against `main` | Author: review and merge after #58 |

Two pull requests are open, which is the limit. No new task is started until one is merged.

### Review of #58

The `code-reviewer` agent reviewed `origin/main...feat/claude-provider-model-tiers`. Verdict: fix-before-merge, with two major findings, five minor ones and two questions. All were fixed in commit `40bd661` on that branch.

- Major: an error event inside an open stream was treated as an invalid request, so an overloaded provider produced an error without retry or failover.
- Major: a transport error while the stream is read escaped as a raw exception (HTTP 500).
- Minor: truncation code not known to the failover list; a stale README sentence; the host checkout could move ahead of the running containers on a failed deployment; documentation broader than the script; no tests for the host script.
- Questions that led to changes: thinking blocks are no longer removed on a model switch; tool calls abandoned by a fallback inside one response are no longer executed.

What the review could not cover, and what remains open for #58: live behavior of the API (model ids, effort levels, caching, failover with an unchanged history), and the production host's `.env`.

### Next steps, in order

1. After the author has placed the key locally: run `pytest -m live`, ask the visitor chat and the Admin Agent one question each on the local stack, parse one CV, and confirm that a second request reports cached input tokens. Force one failover (first model set to an id that does not exist) and confirm the standby accepts the history. Record the results here and in pull request #58.
2. After #58 is merged: confirm `deploy-to-aws` succeeded and `/api/health` reports `"chat": "configured"`; ask the live chat one question; confirm that no `GEMINI` line is left in the host `.env` by reading the deployment log line of `sync-ai-env`.
3. After this branch is merged: the first task goes through the full loop from `TASKS.md`.

### Known gaps

- `ruff` is not part of CI. Thirteen older import-order findings remain in files this work did not touch; `scripts/check.sh` lints only the files a branch changes.
- No test covers what the visitor chain does with a truncated response, only that the adapter reports it.
- The unattended loop is not set up; sessions are started by the author.
