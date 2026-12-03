# Redis query cache — deployment notes

> Provider note (2026-12-03): this dated record describes the Google Gemini adapter the project used at the time. That adapter was removed and the application now calls the Claude API; see [decisions](decisions.md). The text below is kept unchanged as a record.

**Prepared for review; not deployed.** The PR includes query/command separation with one PostgreSQL primary, Redis public-data caching, article-only SSE, and the shared Gemini 3.8 → 3.6 model order. It adds no PostgreSQL replica or gRPC and does not change the public Nginx host.

## Before the approved deployment

Update only these nonsecret values in the existing production root `.env`, preserving the current credentials and settings:

```dotenv
GEMINI_MODELS=gemini-3.8-flash,gemini-3.6-flash
REDIS_URL=redis://redis:6379/0
CACHE_TTL_SECONDS=28800
```

The Python and template model defaults are 3.8 → 3.6; existing environment values still win. The Redis container is included in both Compose files, has no host port, uses a 128 MiB container limit and a 96 MiB data limit, and does not persist cached data. It shares the internal application network in production. Cache reads fall back to PostgreSQL during Redis outages; the application does not require Redis to become healthy before starting. A native host process needs a reachable Redis address instead of the container hostname.

The existing CD flow builds the images, runs Alembic, and starts the Compose stack after merge and CI. It is not run for a pull request. The migration adds an invalidation outbox and triggers on public content tables. If production uses a separate schema owner and limited runtime role, apply the updated `grant_runtime_access.py --role <existing-runtime-role>` with the existing owner configuration after migration. Owner-based deployments already have access. No new user or password is created.

After deployment, verify the configured model through health and actual attempt traces, a public read, an authenticated edit, cache invalidation, and article SSE delivery through both Nginx proxies. The frontend proxy emits `X-Accel-Buffering: no`; the public proxy must honor that header and allow the heartbeat stream. This last public-path check has not been performed on production. Admin changes still require explicit approval.

## Rollback

For application rollback, revert the reviewed PR and use the existing deployment pipeline. An additive outbox table and triggers can remain during code rollback. If removing the migration later, first disable `REDIS_URL` and stop the new application workers, then explicitly downgrade the migration. Do not remove the table while an active invalidation worker uses it. Disabling the URL bypasses caching and article SSE; an empty URL is an intentional off switch.

## Cache scope

Redis caches deterministic public data, keyed by the tool name and normalized arguments:

- `get_project`, `list_portfolio_content`, `search_projects`
- `get_engineering_background`, `get_skill_evidence`, `get_interview_preparation`
- `get_technical_skills`, `get_profile_info`, `get_contact_info`

A warm hit avoids the underlying database read. The same tool and arguments can reuse data across visitor questions; complete model answers are not cached. `filter_projects` only returns a UI action and performs no database fetch. Private Admin Agent workspace reads and write/approval operations do not use the shared public cache.

## Repository scope

The repository keeps application code, migrations, operational scripts and regression tests. Benchmark harnesses, generated diagrams, screenshots and measurement bundles are retained separately in the Obsidian portfolio vault. They are not deployment inputs.

`backend/scripts/grant_runtime_access.py` is an existing operational helper, not a benchmark: its only change for this release grants the limited database runtime role access to the invalidation outbox. It contains no environment credentials.

The optional Redis integration tests use `PORTFOLIO_TEST_DATABASE_URL` (a migrated disposable database whose name ends in `_test`) and `PORTFOLIO_TEST_REDIS_URL`. They create their own project fixtures and do not depend on the removed benchmark seed scripts.
