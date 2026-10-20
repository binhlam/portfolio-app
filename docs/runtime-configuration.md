# Single-file runtime configuration with Docker Compose

Updated 20 October 2026. This supersedes the unactivated custom Apply/Parameter Store
proposal. Source changes are prepared for review on `feat/single-env-runtime-configuration`; production activation has not been performed.

## Implemented behavior

Use **one ignored root `.env` per installation**, next to `docker-compose.prod.yml`.
Both Compose backend services use `env_file: ./.env`. Compose reads every key/value
in that file when creating backend, including newly added feature keys. There is no
custom script, AWS parameter allowlist, additional backend env file, SSM Command
document, installer, configuration Terraform resource or deployment Apply hook.
The ordinary GitHub code-deployment workflow remains in place.

The shared file is not copied into the image or mounted inside backend. Compose
injects its entries as process environment. Backend Settings reads process variables;
its native `backend/.env` fallback is a separate non-Docker development option and
is not required for Docker. Unknown environment entries do not automatically create
Settings attributes: feature code must consume the key or declare its Settings field.
Optional fields can have Python defaults; existing required/validated settings such
as `GEMINI_MODELS` remain validated.

The root `.env` also supplies `${...}` interpolation for Compose. Explicit service
`environment` overrides `env_file`. Retained overrides are the database URL assembled
from DB variables (or local `DOCKER_DATABASE_URL`), existing Compose model/timeout and
local S3/Grafana defaults, local proxy token/metadata behavior, and production guards:
`ALLOW_DEV_ADMIN_LOGIN=false`, empty `LOCAL_ADMIN_PROXY_TOKEN`, and
`AWS_EC2_METADATA_DISABLED=false`. Changing these explicit overrides is intentionally
not accomplished by adding a conflicting value to the shared file. Ordinary new
feature keys have no such override and require no YAML change.

Only backend imports the whole file; frontend, database and monitoring services
continue receiving their explicitly configured values. Backend therefore also sees
unrelated service values present in the shared file: this is the accepted tradeoff
of using one file. Never attach the shared file to the browser/frontend. `.gitignore`
and `backend/.dockerignore` exclude real env files. Keep host file permissions
restricted (for example `chmod 600 .env`), and do not print expanded Compose config.

## AWS prerequisites (configure once)

1. Select the correct region and existing private core EC2 instance. Ensure SSM Agent
   is installed and running. Attach `AmazonSSMManagedInstanceCore` to its instance
   role, or equivalent least-privilege agent permissions. Preserve existing S3,
   SNS and logging permissions; do not replace the existing role blindly.
2. Ensure outbound HTTPS/DNS connectivity to the regional Systems Manager endpoints
   through the existing egress route or appropriate VPC endpoints. A private subnet
   alone does not establish SSM connectivity. No inbound SSH port or public IP is
   required for Session Manager. Endpoint/NAT costs depend on the chosen network;
   this change does not provision either.
3. Give your operator identity permission to start/terminate/resume sessions for the
   intended instance using the approved session document. In the EC2 Console choose
   the instance → Connect → Session Manager. Confirm access before changing values.
4. Deploy the reviewed code once, including both frontend/backend runtime-login
   changes and Compose files. The removed automation was never activated by this
   task, so there are no task-created AWS resources to uninstall.
5. Keep the existing `/opt/Portfolio/.env`; add missing application values in place.
   Do not replace its existing database password/user/database. Leave local static
   AWS keys out of production when using the EC2 IAM role. Remove stale explicit
   `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, profile/endpoint
   overrides from a copied local file; explicit credentials can supersede the role.
   Verify containers can reach IMDS with your existing network/hop-limit settings.
6. If session transcripts are enabled, terminal input/output may be captured. Use an
   approved method for entering secrets without exposing them to shell history or
   transcripts. Do not paste `.env` contents into chat, issues or workflow output.

References: [Session Manager setup](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-getting-started.html),
[session logging](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-logging.html),
[Compose env_file](https://docs.docker.com/reference/compose-file/services/#env_file).

## File shape (examples only; preserve real existing values)

```dotenv
POSTGRES_DB=portfolio
POSTGRES_USER=portfolio_owner
DB_PASSWORD=replace-on-server
GEMINI_API_KEY=replace-on-server
GEMINI_MODELS=your-enabled-model-id
GOOGLE_CLIENT_ID=your-public-client-id.apps.googleusercontent.com
MODEL_TIMEOUT_SECONDS=60
MEDIA_STORAGE_MODE=s3
USE_S3_MEDIA=true
S3_BUCKET_NAME=your-existing-media-bucket
AWS_REGION=eu-central-1
CDN_BASE_URL=https://your-existing-cdn-domain
GRAFANA_PUBLIC_URL=https://your-monitoring-domain
SNS_TOPIC_ARN=your-existing-topic-arn
# Example optional future feature; code must already consume it:
DOCUMENT_TIMEOUT_SECONDS=90
```

Quote values according to Compose dotenv syntax; single quotes preserve literal
`$` characters. Do not shell `source` this file as a substitute for `env_file`.
These variables are application configuration, not changes to the entire Linux
machine environment. Avoid adding process-control variables such as `PATH` or
`PYTHONPATH` unless a feature explicitly requires them.

## Routine edit and apply (no image build)

Coordinate configuration edits with code deployments; concurrent operations can
race. Expect brief backend downtime during replacement.

In the Session Manager terminal, use the account that owns the checkout/has Docker
access (or appropriate sudo). This procedure assumes `/opt/Portfolio` and the current
production Compose file; verify the host path before running it.

1. Make a protected copy of `.env` **outside the repository**, for example in a
   restricted operator backup directory. Edit the original `.env` in place. Keep
   the backup until validation succeeds; remove it according to your secret-retention
   policy afterward. The procedure provides manual rollback, not automatic rollback.
2. From `/opt/Portfolio`, validate syntax without printing resolved credentials:

   ```sh
   docker compose -f docker-compose.prod.yml config -q
   ```

   This checks Compose syntax, not key validity or whether an AWS credential works.
3. Recreate only backend with the locally available image:

   ```sh
   docker compose -f docker-compose.prod.yml up -d --no-build --pull never --no-deps --force-recreate backend
   ```

   `docker compose restart` retains the old environment. Do not run `down`, rebuild
   images or restart the database for this operation. For local Docker use the same
   command without `-f docker-compose.prod.yml`.
4. Validate and reload Nginx so its upstream resolves the new backend container:

   ```sh
   docker compose -f docker-compose.prod.yml exec -T frontend nginx -t
   docker compose -f docker-compose.prod.yml exec -T frontend nginx -s reload
   curl --fail --silent --show-error http://localhost/api/health
   ```

   Retry health briefly while backend workers start. Check the API and database
   health fields, rather than assuming HTTP 200 alone means every dependency is
   healthy. Refresh the browser and verify the feature whose configuration changed.
5. For Google login, check a fresh login page. For S3 changes, test a real authorized
   upload and verify that its returned URL uses `CDN_BASE_URL` and the asset loads.
   Health alone does not prove S3 permissions, OAuth origins or Gemini quota.

If validation fails, restore the protected previous `.env`, repeat the same backend
recreate and Nginx reload, and check health. Do not roll back database data/schema.
A rollback restores configuration only, not an incompatible new code release.

## Adding, changing and deleting keys

- Add `NEW_FEATURE_ENABLED=true`: next backend creation receives it without YAML edits.
- Update a value: next backend creation receives the replacement.
- Delete an optional key: next backend creation no longer injects it, so application
  defaults apply unless an image ENV/explicit Compose override still supplies it.
- Blank is different from absent. `KEY=` supplies an empty string; it does not mean
  “use the default” for every parser. Required/invalid values can prevent startup.
- New feature implementation still requires its normal code release. Later value
  changes require no rebuild when the code is already in the deployed image.
- Editing `.env` does not rotate an existing PostgreSQL database password; database
  credential rotation is a coordinated separate operation.

## Frontend runtime settings

Google Client ID is read from backend `/api/analytics/login-options` with
`Cache-Control: no-store`. Only `dev_login` and `google_client_id` are public. Login
waits for configuration and reports load/missing-ID errors without stale build
fallback. After the initial code release, changing `GOOGLE_CLIENT_ID`, recreating
backend and refreshing the login page works without a frontend build. Existing
Google OAuth origin/redirect restrictions still apply.

Arbitrary `VITE_*` variables do **not** become browser runtime settings just because
they exist in `.env`; a future public setting needs an explicit safe runtime reader.
Never expose secrets through a VITE variable or general environment-dump endpoint.

## Verification

Verified on 20 October 2026:

- Full backend suite: **164 passed, 3 skipped** against a newly migrated disposable
  PostgreSQL 16 database. The three skipped cases are opt-in live Gemini tests.
- Both real Compose backend definitions: add/update/delete arbitrary keys, preserve
  existing defaults and database mapping, prevent production development-login
  overrides, and keep arbitrary shared values out of other services.
- Two real Docker lifecycle cases: quoted literal dollar/hash values survive;
  restart retains the old environment; recreate reads changed/new keys; deletion
  restores a synthetic feature's code default; the image ID remains unchanged.
- Frontend: **58 tests passed across 13 suites**; production TypeScript/Vite build
  passed. Existing bundle-size/dynamic-import warnings remain non-fatal.
- Browser: **12/12 passed** with the actual API and disposable PostgreSQL, fixture
  model/AWS, at widths 390/768/1024/1440/1920 and a 720×500 reflow viewport. Mobile
  tests were corrected to switch Draft/Chat tabs as the implemented UI requires;
  viewport, keyboard focus and refinement assertions remain enabled.
- Terraform formatting/validation and **2 offline mock tests passed** after removing
  the custom resources/tests. Both actual root Compose configurations validate with
  `config -q`; changed Python passes Ruff and `git diff --check` passes.

The lifecycle checks use synthetic values, an existing Python image, no network and
no application volumes. Database/browser checks use a separate disposable PostgreSQL
container; all fixture containers are removed afterward. Runtime Portfolio containers
and content were not replaced or edited. Production SSM/IAM, OAuth and S3 remain AWS
acceptance checks for the operator; no live cloud configuration has been applied.
The verification above did not deploy the application or activate AWS configuration; production rollout remains a separate step.

To repeat only the configuration contract and lifecycle cases from `backend/`:

```sh
GEMINI_MODELS=fixture RUN_COMPOSE_ENV_DOCKER_TESTS=1 .venv/bin/python -m pytest tests/unit/test_compose_environment.py -q
```

Docker Compose CLI is required; the opt-in lifecycle cases additionally require a
running Docker engine and the local `python:3.12-alpine` image (they never pull).
For the full database/browser suite, configure a separately migrated database ending
in `_test`, set both `DATABASE_URL` and `PORTFOLIO_TEST_DATABASE_URL` to it, and use the
existing [admin acceptance checklist](admin-review-workspace.md). Never point reset
or browser-test servers at runtime content.
