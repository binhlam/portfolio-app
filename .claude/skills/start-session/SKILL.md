---
name: start-session
description: Begin a working session on the Portfolio repository. Reads the recorded state, confirms what was merged and deployed since the last session, files new inbox lines as GitHub issues and picks the next task. Use at the start of every session, or when asked to "continue the work", "pick the next task" or "what is the state".
---

# Start a session

The goal is to know the true state of the project from the repository and GitHub before touching code. Do the steps in order; do not skip one because the answer seems obvious.

## 1. Read the recorded state

Read `CLAUDE.md`, `docs/process/README.md`, `docs/process/STATE.md` and `docs/process/BLOCKED.md`. Run `git fetch origin` and work from `origin/main`: a local checkout can be far behind.

## 2. Compare with GitHub

```bash
gh pr list --state open --json number,title,headRefName,statusCheckRollup,reviewDecision
gh pr list --state merged --limit 10 --json number,title,mergedAt,mergeCommit
gh issue list --state open --label agent-ready --json number,title,createdAt
```

For each pull request that `STATE.md` lists as open and GitHub now shows as merged:

1. Find the workflow run for the merge commit: `gh run list --commit <sha> --json name,conclusion,databaseId`. The job `deploy-to-aws` has to be `success`.
2. Run the production check from `docs/runbook.md`.
3. Write the result into `STATE.md` (merged, deployed, production check passed or failed). When the deployment or the check failed, stop here and report; do not start new work on top of a broken production.

Then clean up after each pull request whose merge and production check are now recorded, from the root checkout:

```bash
git worktree list                                  # find the worktree of the merged branch
git -C .worktrees/<name> status --short            # must print nothing
git worktree remove .worktrees/<name>
git branch -d <branch>
git switch main && git merge --ff-only origin/main # the root follows main
```

If the status command prints files, do not remove the worktree and do not use `--force`: list the files in your report and leave the decision to the author. If the root checkout is not on `main` or has changes of its own, report that as well and do not reset it.

For each open pull request with a failing check or a review comment, that pull request is the first task of the session.

## 3. File the inbox

Most tasks arrive as issues that already carry `agent-ready`, created by the assistant after the author confirmed a draft; nothing is to be done for those here. `TASKS.md` is only the path for lines the author wrote by hand, and it is normally empty. For every line under "New":

1. Write an issue: a title, the author's line quoted unchanged, acceptance criteria as a checklist that a test or a look at the running app can confirm, and what is out of scope. When the line can be read in two ways, write both readings into the issue as a question and add it to `BLOCKED.md`.
2. Create it with `gh issue create`. Do not add `agent-ready`: the author has not confirmed your reading of a hand-written line, and approves the issue by adding that label.
3. Delete the line. The file keeps no list of filed tasks; the issues are the record.

Commit the `TASKS.md` change on the session's working branch, not on `main`.

## 4. Choose the task

- Two pull requests are open, or two worktrees exist: stop. Report the state and what each pull request waits for.
- Otherwise take the oldest `agent-ready` issue with no open pull request, skipping any issue that has an entry in `BLOCKED.md`.
- No such issue: report that the queue is empty. Work that seems worth doing is proposed as an issue with the label `agent-proposed`, not started.

## 5. Report before building

State in a few lines: what was merged and verified since the last session, what is open, what is blocked, and which issue this session takes. Then create the branch and its worktree from `origin/main`, as `docs/process/README.md` ("Checkouts") describes, and start there.

## Limits

Never merge, deploy or push to `main` or `production`. Never read or enter a key; a step that needs one goes into `BLOCKED.md` with the command for the author.
