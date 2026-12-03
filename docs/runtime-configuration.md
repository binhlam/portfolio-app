# Runtime configuration: one root .env as the source of truth

Updated 20 October 2026, review branch `feat/single-env-runtime-configuration`,
[PR #11](https://github.com/binhlam/Portfolio/pull/11). Production activation is pending.

## Configuration contract

Use **one ignored root `.env` per installation**, next to the Compose files. The
single template is [`.env.example`](../.env.example). Both backend services have
`env_file: ./.env` and **no `environment` block**. New keys, changed values and removed
keys are read when backend is recreated. No Compose default or override supplies a
replacement application value. No custom Apply script, Parameter Store automation,
SSM Command document or configuration-specific Terraform resource is required.

Native Python runs also read this root `.env`; `backend/.env` is no longer read.
Frontend reads public Google login settings from the API; it has no environment file.
Legacy ignored files are not automatically deleted or imported. Do not use them as
configuration sources. Update existing files in place rather than replacing real
passwords with example placeholders.

`APP_ENV`, `DB_HOST`, `DB_PORT`, `POSTGRES_USER`, `DB_PASSWORD` and `POSTGRES_DB` are required backend settings. The AI features call the Claude API with `ANTHROPIC_API_KEY`; `AI_PROVIDER` accepts only `anthropic`, the one provider adapter. `ANTHROPIC_MODELS` is the model order of the Admin Agent (the CV parser uses its first entry, without a fallback) and defaults to `claude-sonnet-5-5,claude-sonnet-5`. `VISITOR_ANTHROPIC_MODELS` (default `claude-sonnet-5-5:low,claude-haiku-5-5`) and `ADMIN_ANTHROPIC_MODELS` give each agent its own order and fall back to `ANTHROPIC_MODELS` when empty. An entry may add an effort level after a colon (`claude-sonnet-5-5:low`; `low`, `medium`, `high`, `xhigh` or `max`); without one the agent's default applies (visitor chat low; Admin Agent medium, its researcher low), and an unknown level is rejected at startup. A leftover `GEMINI_*` variable is ignored: no code reads it. In production the deployment writes `AI_PROVIDER` and `ANTHROPIC_API_KEY` into the host's `.env` from the `ANTHROPIC_API_KEY` repository secret and deletes `GEMINI_*` lines (`.github/scripts/sync-ai-env.sh`). The author sets that secret by hand (`gh secret set ANTHROPIC_API_KEY`, which asks for the value); no script that copies a key is kept in this repository. `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` turn on agent observability (both empty keeps it off); `LANGFUSE_BASE_URL` selects the Langfuse region and `LANGFUSE_PROJECT_URL` is the page Admin > Agent Observability opens. See [agent observability](agent-observability.md). Blank or comma-only values are rejected. Python Settings validates them and
constructs the PostgreSQL URL internally using SQLAlchemy URL construction, correctly
escaping passwords/usernames with special characters. `DATABASE_URL`,
`DOCKER_DATABASE_URL` and `MIGRATION_DATABASE_URL` are no longer application inputs;
remove old entries to avoid confusing a future operator. No assembled URL is needed
in the container environment. Optional feature settings have typed safe fallbacks
for omission; the template explicitly lists all current deployment settings so
normal operation is configured and inspected in `.env`, not Compose.

For a separate schema-owner role, set both `MIGRATION_DB_USER` and
`MIGRATION_DB_PASSWORD` in the same file. Alembic and explicit grant operations build
an owner URL from those credentials plus the same host/port/database. The application
continues using `POSTGRES_USER`/`DB_PASSWORD`. Without an owner pair, migrations use
the normal connection, which suits the existing owner-based Compose deployment.

Production must explicitly set `APP_ENV=production`, `ALLOW_DEV_ADMIN_LOGIN=false`,
and an empty `LOCAL_ADMIN_PROXY_TOKEN`. Python rejects production development-login
settings instead of silently overriding `.env`. `AWS_EC2_METADATA_DISABLED` is also
explicit: normally `true` locally and `false` on EC2 when using the instance role.
There is no inference of production from a Compose filename: set the mode correctly.

Only backend imports the whole shared file. Other services receive narrowly mapped
variables in their required names, **without embedded deployment values/defaults**:
PostgreSQL's `POSTGRES_PASSWORD` reads `DB_PASSWORD`, Nginx receives only the optional
shared proxy token locally, and Grafana receives its named settings. The exporter uses a credential-free host/port/database DSN plus driver `PGUSER`/`PGPASSWORD` inputs, avoiding the legacy exporter parser's failure on whitespace passwords and keeping credentials out of its DSN. These mappings connect services; they do not define another configuration source.
Backend also sees any unrelated service values in the shared file, an accepted
tradeoff of using one file. Never import it wholesale into frontend.

Do not copy `.env` into the image. It is ignored by Git and the backend Docker build.
Restrict host permissions (`chmod 600 .env`). Process environment / explicit Settings
arguments can be used by isolated tests/CI and override native dotenv loading; normal
Compose operation obtains backend values from the root file only. Coordinate edits
with code deployment so they do not race.

## Before deploying this revision to AWS

This revision removes old Compose fallbacks, so **prepare the existing production
`.env` before running the new deployment**. The old running containers keep their
existing environment until replaced.

1. Configure Session Manager for the existing private core instance: running SSM
   Agent, instance-role agent permissions such as `AmazonSSMManagedInstanceCore`,
   operator session permissions, and outbound HTTPS/DNS connectivity to the regional
   SSM endpoints through existing egress or suitable VPC endpoints. Preserve existing
   S3/SNS/logging permissions. No inbound SSH/public IP is needed for this access.
2. Open EC2 → instance → Connect → Session Manager. Use the account owning
   `/opt/Portfolio` with Docker access (or appropriate sudo). Check the checkout path.
3. Make a protected backup outside the checkout. Add the required components to the
   **existing** `/opt/Portfolio/.env`, preserving the current database/user/password:

   ```dotenv
   APP_ENV=production
   DB_HOST=db
   DB_PORT=5432
   POSTGRES_USER=your-existing-database-user
   POSTGRES_DB=your-existing-database-name
   DB_PASSWORD='your-existing-password'
   ALLOW_DEV_ADMIN_LOGIN=false
   LOCAL_ADMIN_PROXY_TOKEN=
   AWS_EC2_METADATA_DISABLED=false
   ```

   `db:5432` is for this stack's existing PostgreSQL service. If the real target is an
   external database, keep that target's actual host/port. These are not commands to
   reset credentials. Changing `.env` does not rotate an existing database password.
4. Remove retired URL variables and rename `DOCKER_LOCAL_ADMIN_PROXY_TOKEN` to
   `LOCAL_ADMIN_PROXY_TOKEN` where applicable (production token stays empty). Check
   the single template for other missing values. `AWS_REGION` is required by the
   production awslogs configuration. Production does not require local-only Grafana
   container settings or `DB_HOST_PORT`; those are consumed by the local stack.
5. On EC2 prefer IAM-role credentials. Omit local static AWS keys/session tokens and
   stale profile/endpoint overrides when using the role; they can supersede it.
   Verify the existing container network/IMDS configuration supports the role.
6. Deploy the reviewed code once, backend and frontend, after the file is ready.
   This release changes URL assembly and Nginx's token name, so backend-only source
   replacement is insufficient for the initial local-login transition.
7. Verify API/database health, a fresh Google login page and a real authorized S3
   upload whose returned URL uses the CDN domain. Unit/fixture tests do not prove
   live IAM, OAuth origins, Claude API quota or bucket access.

If session transcripts are enabled, terminal input/output can be captured. Use your
approved secret-entry method; avoid echoing secrets into history/logs and never print
expanded Compose config. The removed automation was never activated by this task;
there are no task-created cloud resources to uninstall.

References: [Session Manager setup](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-getting-started.html),
[session logging](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-logging.html),
[Compose env_file](https://docs.docker.com/reference/compose-file/services/#env_file),
[SQLAlchemy URL construction](https://docs.sqlalchemy.org/en/20/core/engines.html#creating-urls-programmatically).

## Routine changes after the initial deployment

1. Back up `.env` outside the checkout and edit that same file. Restrict the backup
   and remove it according to your secret-retention policy after validation.
2. Validate Compose without displaying expanded credentials:

   ```sh
   cd /opt/Portfolio
   docker compose -f docker-compose.prod.yml config -q
   ```

   This validates service wiring, not Python Settings, external credentials or quota.
3. Recreate only backend with the locally available image; no image build/pull,
   migrations, database restart or `down` operation:

   ```sh
   docker compose -f docker-compose.prod.yml up -d --no-build --pull never --no-deps --force-recreate backend
   ```

4. Validate/reload Nginx to resolve the replacement backend and check health:

   ```sh
   docker compose -f docker-compose.prod.yml exec -T frontend nginx -t
   docker compose -f docker-compose.prod.yml exec -T frontend nginx -s reload
   curl --fail --silent --show-error http://localhost/api/health
   ```

   Allow workers to finish starting; check API and database health fields, not HTTP
   200 alone. Refresh the browser and verify the feature whose values changed.

A simple container `restart` retains the old environment. New feature code still
needs its normal code deployment once; later supported key/value changes need only
recreation. Changes to another service's own settings require recreating that service
as appropriate. For the local stack omit `-f docker-compose.prod.yml`.

If validation fails, restore the previous compatible `.env`, recreate backend,
reload Nginx and check health. Rollback is manual and configuration-only; this does
not undo a code/schema release. Expect brief backend downtime and coordinate changes.

## Local and native operation

For a new installation, copy the root `.env.example` to `.env` and configure actual
values. For an existing installation merge missing keys; never overwrite it blindly.
Docker uses `DB_HOST=db`, `DB_PORT=5432`. A native backend connecting through the local
Compose port uses `DB_HOST=127.0.0.1`, `DB_PORT=<DB_HOST_PORT>` instead; change the one
file for the actual execution mode. There is no hidden Docker URL override. The native `scripts/dev.py` launcher also passes the root file to Uvicorn so SDK environment consumers receive the same values; a manual native Uvicorn launch must use its `--env-file` option too.

Set `APP_ENV=local` before running
`python3 backend/scripts/configure_docker_local_admin.py`. It writes local-only login
settings and one shared `LOCAL_ADMIN_PROXY_TOKEN` to the root file, reuses a valid
quoted/unquoted token and refuses a production file. Nginx receives only that token;
loopback/peer checks still apply. The native provisioner creates only a fresh local
DB/roles and the same root file; it refuses existing resources/files. It never runs
automatically at application startup. Optional owner components support explicit
Alembic/grant operations without exporting a full database URL.

## Frontend runtime settings

Google login fetches only public `google_client_id` and `dev_login` from backend
`/api/analytics/login-options`, with `Cache-Control: no-store`. It waits for valid
settings and has no stale VITE build fallback. After the initial release, changing
`GOOGLE_CLIENT_ID`, recreating backend and reloading the login page requires no
frontend rebuild. Existing OAuth origin/redirect restrictions still apply.
Arbitrary future `VITE_*` variables remain build-time unless explicitly implemented
through a safe public runtime reader. Never expose secrets or an environment dump.

## Verification

Verified on 20 October 2026:

- Full backend regression: **186 passed, 3 skipped** against a newly migrated
  disposable PostgreSQL 16 database. The three skipped cases are opt-in live model
  checks; model/AWS behavior in regression/browser tests is fixture-based.
- Both real Compose definitions have no backend `environment` block. Tests verify
  arbitrary new/updated/deleted keys, explicit .env values, no reintroduced YAML
  defaults, correct required-key/port validation and production login rejection.
- Python URL tests cover special characters in usernames/passwords, IPv6 host syntax,
  separate migration-owner components, secret-safe representations/errors and ignored
  legacy full-URL variables. Native Settings points at the single root file.
- Real disposable Docker checks verify restart versus recreate, unchanged image ID,
  key removal/default behavior, literal dollar values, actual PostgreSQL connections
  with a password containing spaces and URL punctuation, and successful exporter
  `pg_up=1` with that same password. The exporter uses `PGUSER`/`PGPASSWORD` so its
  legacy DSN parser never receives the password. Read-only mounts supply the current
  config module to a cached backend image; no application data volume is mounted.
- The actual Nginx entrypoint passes all three container checks: blank token, valid
  canonical token, and invalid-token rejection. The local-login helper also refuses
  production and preserves an existing quoted token in temporary-file tests.
- Frontend: **58/58 passed across 13 suites** with `npm test -- --maxWorkers=2`;
  TypeScript/Vite production build passed with existing non-fatal bundle warnings.
  An earlier concurrently loaded run hit the archive-navigation test's 15-second
  timeout; the complete bounded-worker rerun passed without changing that test.
- Browser: **12/12 passed** with the actual test API, disposable PostgreSQL and
  fixture model/AWS, including 390/768/1024/1440/1920 widths and 720×500 reflow.
- Changed Python passes Ruff from the backend project directory; shell syntax,
  actual local/production Compose validation, YAML contract and `git diff --check`
  pass. Terraform source is unchanged in this refinement; the earlier two offline
  mock checks remain separate evidence, not a new AWS verification.

All disposable containers/networks are removed afterward. Existing local root .env
values were preserved and missing formerly implicit values materialized from the
running local configuration; the shared proxy-token key was renamed in that same
ignored file. No runtime Portfolio container was restarted/replaced and no runtime
content was mutated. AWS permissions, OAuth origins, Claude API quota and live S3/CDN
still require production acceptance checks. No production deployment was performed.

To repeat the focused configuration checks from `backend/`:

```sh
RUN_COMPOSE_ENV_DOCKER_TESTS=1 .venv/bin/python -m pytest tests/unit/test_config.py tests/unit/test_compose_environment.py -q
```

Docker lifecycle cases require a running local engine and cached backend, frontend,
PostgreSQL 16 and exporter images; they never pull/build. For the complete database
and browser suites, use the explicit component-based fixture setup in the
[admin acceptance checklist](admin-review-workspace.md). `PORTFOLIO_TEST_DATABASE_URL`
is a test-only safety/fixture descriptor ending in `_test`; the app itself receives
connection components. Never point reset or browser servers at runtime content.
