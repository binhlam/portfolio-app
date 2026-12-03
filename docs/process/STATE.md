# State

The agent rewrites this page at the close of every session. It says what is true now; history is in Git and in the pull requests. Every claim names how it was verified: fixtures, live service, merged, or production.

## Last session: 2026-12-03

### Released

| Pull request | What it did | Verified |
| --- | --- | --- |
| #59 | The working process: `CLAUDE.md` as the only rules file, the task intake, this page, the skills, the developer and reviewer agents, the pull request guide, the runbook, `scripts/check.sh`, the `process-check` CI job | Merged on 2026-12-03 (commit `a91a8f6`). Production: the `deploy-to-aws` job succeeded; `/api/health` reports `"status": "ok"` and `"chat": "configured"`; one question to the live chat was answered. The public mirror run succeeded and the mirror shows `CLAUDE.md` and no `AGENTS.md`. |
| #58 | All AI features call the Claude API; Gemini adapters, dependency and settings removed; the deployment writes the key to the host | Merged on 2026-12-03 (commit `523692e`), verified in production the same day; details are in that pull request. |

### Open pull requests

| Pull request | Branch | What it does | Verified | Waits for |
| --- | --- | --- | --- | --- |
| #61 | `docs/worktree-rule` | Records the checkout rule (issue #60): root on `main`, one worktree per issue under `.worktrees/`, at most two, removed after the merge is verified | Documentation only. The commands in the rule were run once by hand during the cleanup below; the developer agent has not yet followed them in a session of its own | Author: review and merge |

### Checkout cleanup on 2026-12-03

Done by hand, with the author's agreement, before the rule existed:

- The root checkout had been on a branch merged long ago, 103 commits behind `main`, with uncommitted files. Those files are kept in the local branch `backup/root-wip`, which is never pushed. The root is now on `main` at `a91a8f6` and clean.
- The author's private working records, which older commits still tracked, were copied aside before the switch and put back as ignored files; the file counts before and after are equal.
- The six worktrees of merged pull requests were removed, after checking that none held a file the root does not have, and 33 local branches already merged into `main` were deleted. Four local branches that were never merged remain; the author decides about them.

### Next steps, in order

1. After #61 is merged: remove its worktree as the rule says. That is the first run of the cleanup step in `start-session`.
2. The first task then goes through the full loop: a confirmed draft, an issue, a developer session in its own worktree, a pull request.
3. The author decides whether the local branch `backup/root-wip` and the four unmerged local branches can be deleted.

### Known gaps

- `ruff` is not part of CI. Thirteen older import-order findings remain in files this work did not touch; `scripts/check.sh` lints only the files a branch changes.
- No test covers what the visitor chain does with a truncated response, only that the adapter reports it.
- The unattended loop is not set up; sessions are started by the author.
- The developer agent and the skills `start-session` and `finish-work` have not yet been run on a real issue.
- Two developer sessions in parallel have not been tried.
