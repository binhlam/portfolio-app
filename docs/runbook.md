# Runbook

How to run, check, release and repair this project. Each section gives the commands and what a good result looks like. Settings and their meaning are in [runtime configuration](runtime-configuration.md); this page does not repeat them.

## Run it locally

With Docker (closest to production):

```bash
docker compose build
docker compose up -d db redis
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend python scripts/seed.py   # optional: curated sample content
docker compose up -d
curl --fail --silent --show-error http://localhost/api/health
```

The site is at `http://localhost`, the admin area at `http://localhost/admin`, the API documentation at `http://localhost:8000/docs`. Migrations and seeding are explicit commands and never run at startup.

Without Docker, `python scripts/dev.py` starts the backend with reload and the Vite development server; it needs a local PostgreSQL and the values in `backend/.env`.

The model key is read from the ignored root `.env` (`ANTHROPIC_API_KEY`). Without a key the site and the admin area work, `/api/health` reports `"chat": "missing_api_key"`, and a model request returns an error instead of an answer.

## Check a change

```bash
scripts/check.sh --quick   # lint and unit tests, about a minute
scripts/check.sh           # what CI runs: also migrations, integration tests, browser tests, build
```

Run the checks inside the issue's worktree; `docs/process/README.md`, "Checkouts", has its setup. The full run starts its own PostgreSQL container on port 55432 and removes it, so local data is untouched, and only one full run can be active on the machine at a time. It needs Docker, `backend/.venv` and `frontend/node_modules`; the script prints the setup command when one is missing. Tests marked `live` call the real model, are excluded from both runs and from CI, and are run by hand:

```bash
cd backend && .venv/bin/python -m pytest -m live
```

A pull request is described as "fixture-tested" until that command has passed with a real key.

## Database migrations

```bash
cd backend
.venv/bin/python -m alembic revision --autogenerate -m "what changes"
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m alembic check        # fails when the models and the migrations differ
```

Production applies migrations during the deployment, before the new containers start. A migration therefore has to work with the code that is still running: add a column first and remove the old one in a later release.

## Release

A merge into `main` is the release. The workflow `CI/CD Pipeline` runs the three check jobs and then `deploy-to-aws`, which connects through the bastion to the private host and, in `/opt/Portfolio`:

1. stops when there is no model key at all (see below), then checks out the merged commit;
2. writes the model settings into the host's `.env` with `.github/scripts/sync-ai-env.sh`, taking the key from the GitHub secret `ANTHROPIC_API_KEY`;
3. builds the images, applies migrations, starts the containers.

Slack receives the start and the result. To confirm a release by hand:

```bash
gh run list --branch main --limit 3 --json databaseId,conclusion,headSha,displayTitle
gh run view <id> --json jobs --jq '.jobs[] | {name, conclusion}'
curl --fail --silent --show-error https://<production host>/api/health
```

The production host name is not stored in this repository. `deploy-to-aws` has to be `success`, and the health response has to contain `"database": "connected"` and `"chat": "configured"`; its `model` field names the first model of the visitor chain. After a change to the model path, also ask the visitor chat one question on the live site.

## Roll back

Revert the pull request on GitHub and merge the revert; the same pipeline deploys the earlier code. Two limits:

- A revert does not undo a migration. Check whether the reverted code runs on the current schema before merging the revert; when it does not, write a forward migration instead.
- The host's `.env` is not versioned. A revert to code that needs settings which a later deployment removed will start without them. In particular, the change to Claude deleted every `GEMINI` setting from the host: reverting it does not bring the earlier provider back, so a fault in the model path is fixed forward.

## The model key

The key exists in two places: the ignored local `.env` and the GitHub secret `ANTHROPIC_API_KEY`. The deployment copies the secret to the host. To set or rotate it, the author runs the GitHub CLI, which asks for the value and keeps it out of the command line and the shell history:

```bash
gh secret set ANTHROPIC_API_KEY
```

No script that copies or uploads a key is kept in this repository. The next deployment writes the secret to the host. When the secret is empty, the deployment keeps the key that is already on the host; when neither exists, it stops before the host's checkout moves and the running site is unchanged.

## Common failures

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| Deployment fails with `No Claude key` | The secret `ANTHROPIC_API_KEY` is not set and the host has none | Author runs `gh secret set ANTHROPIC_API_KEY`, then re-run the failed job |
| Chat answers "invalid API key" | Wrong or revoked key | Rotate as above |
| Chat answers "model unavailable" | A model id in `*_ANTHROPIC_MODELS` no longer exists | Correct the defaults in `backend/app/config.py` (or the override in the host `.env`, when one is set) and release |
| Chat answers "busy" or "quota" repeatedly | Provider rate limit or spending limit | Check the provider console; the model chain already falls back to the next model once |
| `alembic check` fails in CI | A model changed without a migration | Generate the migration and commit it |
| Browser UI tests fail only locally | Playwright browser missing | `cd frontend && npx playwright install chromium` |
| Integration tests error on a missing table | The test database has no schema | Use `scripts/check.sh`, which migrates and seeds its own database |
| Host disk alert in Slack | Docker images or build cache | See [monitoring](monitoring-process-metrics.md); the deployment already prunes cache older than three days |

## Where else to look

- [Architecture](architecture.md) and the diagrams in `docs/architecture/`
- [Agent observability](agent-observability.md) for traces of model calls
- [Slack notifications](slack-notifications.md) for what each message means
- [AWS deployment plan](aws-production-deployment-plan.md) for the infrastructure
