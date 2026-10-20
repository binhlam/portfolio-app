# Optimization Part 2 — CQRS and Redis

**Updated:** 21 October 2026 · **Status:** implemented and tested locally; not deployed to production.

The portfolio is read-heavy. I am keeping one PostgreSQL database and adding Redis to reuse article data and deterministic MCP tool results. CQRS separates the query and command paths in the application; it does not require a second database.

## Technical Solution Finalized

| Area | Decision |
|---|---|
| Queries | Read Redis first. On a miss, read PostgreSQL and cache the result. |
| Commands | Keep PostgreSQL transactions and revision checks. Invalidate only after commit. |
| Data stores | One PostgreSQL primary and a separate Redis container. No replica. |
| Cached content | Public article details, lists, profile responses, and public MCP read-tool results. |
| Exclusions | Generated answers, chat history, private proposals, approval state, and writes. |
| Freshness | Invalidate on edits; eight-hour TTL is a cleanup backstop. |
| Live updates | SSE refetches only the open article and displays a centered toast. |
| Limits | Redis: 96 MiB data limit, 128 MiB container limit, eviction enabled, no persistence; entries above 2 MiB bypass caching. |
| Protocols | Keep HTTP and MCP. Add no gRPC without a measured benefit. |

![Architecture](assets/optimization-part2-architecture.png)

This shows the intended placement behind the existing Nginx path. Local throughput measurements connect directly to FastAPI; the browser check also exercises frontend Nginx.

## Read: cache hit and cache miss

On a **hit**, Redis returns prepared JSON without querying PostgreSQL or looking up a database version. On a **miss**, the query handler reads committed data from the primary, builds the response, and fills Redis. If Redis is unavailable, it reads PostgreSQL directly.

MCP results are keyed by the tool and its validated arguments. Different questions can therefore reuse `get_skill_evidence(skill="Python")` when the agent chooses that same call. The application does not match questions semantically or cache generated answers. Public-tool validation and visibility checks remain in place; drafts and archived projects do not become chatbot evidence. Private Admin Agent reads retain their authoritative workspace state.

![Read path](assets/optimization-part2-read-path.png)

## Write: commit, invalidate, and update the article

A content change and a small pending-notification record commit together. After a normal save, the application immediately attempts to invalidate the shared cache and publish the change through Redis. If delivery fails, the pending record remains for retry every two seconds. A rollback commits neither the content change nor its notification.

Invalidation switches the active cache namespace **inside Redis**. The next read retrieves current PostgreSQL data and fills the new namespace. No database metadata lookup is added to a cache hit. A request already in flight may return its old snapshot, as agreed, but it cannot refill the newly invalidated cache with that old result.

Each FastAPI worker forwards Redis notifications to its SSE clients. The browser refetches the article currently open, replaces its content, and shows a toast when it changed. It does **not** reload the page, clear chat history, or regenerate an existing chatbot answer. SSE reconnection also triggers a recheck to recover missed notifications.

![Write and article refresh](assets/optimization-part2-consistency.png)

This is near real-time, with a short possible interval between commit and invalidation. Redis outages can extend that interval until retry succeeds. TTL is not a substitute for this delivery mechanism.

## Simple measurement plan

1. Check hit/miss behavior, rollback, invalidation, Redis recovery, and public-data boundaries.
2. Compare baseline and candidate sequentially with the same data and CPU/RAM limits. Read workload: **80% article detail, 10% list, 10% profile**. Record RPS, latency, errors, dropped iterations, CPU, and RAM.
3. Compare repeated MCP calls and paired live Gemini requests separately. Faster retrieval does not by itself prove a significantly faster complete answer.
4. Verify transactional writes and desktop/mobile SSE updates without losing chat state.

The read-test criteria are **p95 below 500 ms, errors below 1%, and zero dropped iterations**. A short test establishes a tested operating point, not an absolute machine maximum.

## Local results

| Observation | Before → after |
|---|---|
| Read p95 at 160 RPS | 10.24 → 5.81 ms |
| Read p95 at 400 RPS | 2530 → 196.07 ms |
| Errors at 400 RPS | 2.84% → 0.00% |
| Background MCP tool, median | 56.95 → 5.75 ms |
| Exploratory synthetic chatbot sample, median | 5.29 → 5.11 s; significant improvement not demonstrated |

The candidate passed the local **400-RPS / 60-second** check; 400 RPS is an offered rate of **24,000 requests per minute**. The 600-RPS probe did not pass. Writes remained correct but gained approximately 3.4 ms of median overhead. Desktop/mobile checks confirmed article-only refresh and preserved chatbot state.

See [the measurement report](Local%20Measurement%20Report.md) for all results, limitations, and evidence, and [the local lab guide](LOCAL-LAB.md) for reproduction steps. The historical **160 RPS AWS** result belongs to Part 1; it is not directly comparable to this synthetic Docker workload.

A subsequent [controlled chatbot evaluation](Chatbot%20Response%20Latency%20-%20Local%20Evaluation.md) uses the actual public content. Redis removed SQL from warmed tool reads, but two Gemini calls still dominated the wait. A separate low-thinking/streaming prototype reached 3.79 s for a complete answer and 2.88 s for first text at the server; quality findings prevent promoting those settings without further work. These model experiments are separate from the Redis implementation.

## Deployment decision

Keep this implementation local for review. Before production, review the migration and runtime grants, provision Redis within the host's memory budget, and verify SSE through both proxies. Separate long-lived SSE from ordinary API latency dashboards. Disabling `REDIS_URL` bypasses the cache and disables SSE; do this before a rollback that removes the invalidation table.

Sources: [CQRS with a shared database](https://learn.microsoft.com/en-us/azure/architecture/patterns/cqrs), [cache-aside](https://learn.microsoft.com/en-us/azure/architecture/patterns/cache-aside), [SSE](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events). Editable diagrams: [architecture](assets/optimization-part2-architecture.puml), [read](assets/optimization-part2-read-path.puml), [write](assets/optimization-part2-consistency.puml).

## Shared model configuration

See [Gemini 3.8 Evaluation and Model Failover](Gemini%203.8%20Evaluation%20and%20Model%20Failover.md) for the shared 3.8 → 3.6 model configuration, measured visitor recovery, and the user-approved model selection. Redis removes repeat data retrieval; it does not eliminate provider-generation latency.
