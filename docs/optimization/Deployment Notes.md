# Optimization Part 2 — Deployment Notes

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

## Results and limits

The local read workload passed 400 offered RPS for 60 seconds; the 600-RPS probe failed its criteria. These are Docker observations, not an AWS capacity guarantee. Writes remain transactional but have extra invalidation overhead. Redis improves repeat data reads and MCP lookups; it has not demonstrated a significant full chatbot answer-time improvement by itself. The user selected 3.8 despite its slower median in the recorded comparison. Default reasoning is retained; browser answer streaming is not part of this PR.

Full raw evidence and preserved document history are in the Obsidian portfolio vault. The repository keeps concise reports, editable diagrams, evidence summaries/manifests, and reproducible lab scripts so the code review is manageable.
