# State

The agent rewrites this page at the close of every session. It says what is true now; history is in Git and in the pull requests. Every claim names how it was verified: fixtures, live service, merged, or production.

## Last session: 2026-12-03

### Released

| Pull request | What it did | Verified |
| --- | --- | --- |
| #58 | All AI features call the Claude API; Gemini adapters, dependency and settings removed; the deployment writes the key to the host | Merged on 2026-12-03 (commit `523692e`). Production: the `deploy-to-aws` job succeeded and its log shows `sync-ai-env: AI settings written (provider anthropic, Gemini settings removed)`; `/api/health` reports `"chat": "configured"` with model `claude-sonnet-5-5`; one question to the live chat was answered through the tool lookup. The public mirror run succeeded. |

### Open pull requests

| Pull request | Branch | What it does | Verified | Waits for |
| --- | --- | --- | --- | --- |
| #59 | `feat/ai-development-process` | The working process: this page, the task intake, skills, the developer and reviewer agents, the pull request guide, the runbook, `scripts/check.sh`, the `process-check` CI job | `scripts/check.sh` passed locally; `check-state-updated.sh` run on real refs. CI runs since the pull request targets `main` | Author: review and merge |

### Review of #58

The `code-reviewer` agent reviewed `origin/main...feat/claude-provider-model-tiers`. Verdict: fix-before-merge, with two major findings, five minor ones and two questions. All were fixed in commit `40bd661` on that branch.

- Major: an error event inside an open stream was treated as an invalid request, so an overloaded provider produced an error without retry or failover.
- Major: a transport error while the stream is read escaped as a raw exception (HTTP 500).
- Minor: truncation code not known to the failover list; a stale README sentence; the host checkout could move ahead of the running containers on a failed deployment; documentation broader than the script; no tests for the host script.
- Questions that led to changes: thinking blocks are no longer removed on a model switch; tool calls abandoned by a fallback inside one response are no longer executed.

What the review could not cover was checked live afterwards (model ids, effort levels, caching, failover with an unchanged history). The production host's `.env` was written by the deployment of #58, as its log shows.

### Next steps, in order

1. After #59 is merged: bring the root checkout to `main`, remove the worktrees of merged pull requests, and record the worktree rule (one worktree per open pull request under `.worktrees/`, removed after the merge is verified) in the process, as agreed with the author.
2. The first task then goes through the full loop: a confirmed draft, an issue, a developer session, a pull request.

### Known gaps

- `ruff` is not part of CI. Thirteen older import-order findings remain in files this work did not touch; `scripts/check.sh` lints only the files a branch changes.
- No test covers what the visitor chain does with a truncated response, only that the adapter reports it.
- The unattended loop is not set up; sessions are started by the author.
