---
name: finish-work
description: Close a piece of work on the Portfolio repository. Runs the full checks, runs the code-reviewer agent on the diff, updates the state, runbook and README, then pushes the branch and opens the pull request. Use when the implementation of an issue is complete, or when asked to "finish", "open the PR" or "hand over".
---

# Finish the work

A pull request is opened only after every step below. A step that cannot be done is named in the pull request description; it is never skipped silently.

## 1. Checks

```bash
scripts/check.sh
```

All of it has to pass on the commit that will be pushed. `scripts/check.sh --quick` is for use while editing and does not count here. A test that fails for a reason outside the change is reported as such, with the output, not disabled.

## 2. Review

Start the `code-reviewer` agent with the base and head of the change (`origin/main...HEAD`). It is read-only and has not seen the implementation discussion, which is the point.

- `blocker` and `major` findings: fix them, run step 1 again, and run the reviewer again when the fix was not trivial.
- `minor` findings: fix them, or leave them with a reason.
- A finding that is wrong: keep it in the record with the evidence that it is wrong.

## 3. Records

- `docs/process/STATE.md`: what changed, how it was verified (fixtures, live service, or not verified), the reviewer's verdict, what is open.
- `docs/decisions.md`: every choice made without the author, with status `needs review`.
- `docs/runbook.md` and `README.md`: compare each statement about commands, flags, environment variables, providers and limits with the change. Edit what became wrong.
- `docs/process/BLOCKED.md`: remove entries that are settled; add what the author has to do before or after merging.

## 4. Pull request

```bash
git push -u origin <branch>
gh pr create --base main --title "<what changes for the user of the system>" --body-file <file>
```

The description contains, in this order:

1. What changed and why, in a few sentences.
2. `Closes #N`.
3. Verification: the commands that ran and their result, and what was not verified.
4. Review: the verdict and one line per finding with how it was handled.
5. README: "updated" with what changed, or "checked, still accurate".
6. Visual evidence: a screenshot of the real build for a UI change, or a diagram of the changed components and their direct neighbors for a backend or infrastructure change, uploaded so that it renders in the description; or "Visual: not applicable (<reason>)". No date on the image.
7. What the author has to do before or after merging, if anything.

No attribution line of any kind goes into a commit or a pull request.

## 5. Stop

After the pull request is open and its checks are green, the session's work on this issue is over. Merging and deploying are the author's steps.
