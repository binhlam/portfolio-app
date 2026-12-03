# Writing a pull request

How a branch, its commits and its pull request are written in this repository. The skill `finish-work` says when each step happens; this page says what the result has to look like. A reader of the pull request has not seen the session that produced it, so the description has to stand on its own.

## Branch

One branch per issue, cut from `origin/main`: `<kind>/<short-description>` in lowercase with hyphens. The kinds in use are `feat`, `fix`, `docs` and `chore`, for example `fix/about-contact-row-alignment`. A branch that depends on an unmerged one is cut from that branch, and its pull request targets that branch (see "Stacked pull requests").

## Commits

- Subject: one line in the imperative that says what the commit does to the system, without a prefix and without a full stop: `Restore Gunicorn process metrics for RAM and CPU monitoring`.
- Body, when the subject does not say everything: a short list of what changed and why. Write it for someone who reads the log later, not as a diary of the session.
- A fix made after review is its own commit; do not rewrite pushed history.
- No attribution trailer and no "generated with" line.
- Never commit a secret, an `.env` file, a script that copies or uploads a key, or an image made only for a pull request.

## Title

The title says what changes for a user of the system, in the same style as a commit subject: `Answer tech-stack questions from the About core stack only`. No issue number, no prefix, no "WIP".

## Description

Write the description to a file and pass it with `--body-file`. Use these sections, in this order, and leave none out; a section with nothing to say states that.

```markdown
## What changes

Two to five sentences: what is different after the merge, and why it was needed.
Then a short list of the main parts when the change has several.

Closes #N

## Before merging

What the author has to do or decide first (a secret, a setting, an order of merges),
with the exact command. "Nothing." when there is nothing.

## Verification

- Each check that ran, as command and result: `scripts/check.sh`: 367 backend tests passed, ...
- What was checked against a live service, named as such.
- **Not verified:** everything that was not run, and why.

## Review

The verdict of the `code-reviewer` agent, then one line per finding: its severity,
what it was, and how it was handled (fixed, left with a reason, or shown to be wrong).

## Docs

README: updated (what changed), or "README: checked, still accurate".
Other documents that changed.

## Visual

One image, or "Visual: not applicable (<reason>)".
```

Rules for the content:

- **Four different claims.** "Tested with fixtures", "tested against the live service", "merged" and "verified in production" are never mixed. A pull request that was only run with fixtures says so.
- **Numbers come from the run.** Test counts and results are copied from the output of the final commit, not from an earlier run.
- **Rollback.** When a revert would not restore the earlier behavior (a migration, a changed host setting, a deleted secret), the description says so and says what to do instead.
- **Nothing private.** No key, host name, account detail or personal data; the description of a merged pull request is quoted in the public mirror's history.
- **Keep it true.** When more commits are pushed, the description is updated in the same step: verification numbers, the review section, the list of changes.

## Visual evidence

- A change to the user interface: a screenshot of the new interface from the real build of the branch (local preview or development server), cropped to the changed part and labeled "local preview of this branch". A second image only when the change needs it (phone width, before and after).
- A change to the backend, the deployment or the process: a diagram that shows only the changed components and their direct neighbors, with the changed parts highlighted and a short legend. Never the full system diagram.
- A change to both carries both. Documentation only, a dependency bump, a rename or tests only: `Visual: not applicable (<reason>)`.
- No date on an image, neither in the title nor in a footer or legend.
- The image has to render inside the description. `gh` cannot upload an image, so it is uploaded as a GitHub attachment through the browser: open the pull request page, give the file to the file input of the comment form, copy the `<img ... user-attachments ...>` line that appears in the comment box, clear the box without posting, and put the line into the description with `gh pr edit --body-file`. Then open the page again and confirm that the image loads.
- When the upload is not possible, the description says "Visual: shown in chat, upload pending" and the author is told. The image is not committed to the repository as a workaround.
- A diagram is committed only when it is also lasting documentation, under `docs/architecture/` with its source.

## Stacked pull requests

A pull request that depends on an unmerged one targets that branch and says in its first paragraph which one has to be merged first. CI in this repository runs only for pull requests against `main` or `production`, so a stacked pull request has no CI until the one below it is merged and GitHub retargets it; the description states this under "Not verified". When the lower branch gets new commits, merge it into the upper branch and push.

## After opening

1. Read the checks: `gh pr checks <number>`. A failing check is the next task; fix it with a new commit, never by weakening the check.
2. Confirm that the description renders: sections, the `Closes #N` link, the image.
3. Update `docs/process/STATE.md` with the pull request number and what it waits for.
4. Stop. Merging is the author's step. After the author reports the merge, the next session confirms the deployment and the production check as described in the runbook, and records the result in `STATE.md`.
