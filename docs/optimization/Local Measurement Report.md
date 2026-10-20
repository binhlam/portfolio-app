# Local Measurement Report — CQRS and Redis

**Date:** 21 October 2026. These are local observations, not production capacity claims.

## Setup and acceptance criteria

Baseline code: `afe24120758725f1876f6fdb12f270213c6126cf`. Implementation commit: `b58db503d83e34416c76830a62fb88237acc83a0` on local branch `feat/local-cqrs-redis-sse`. Both variants used the same backend dependency image and synthetic database: 22 public articles, one archived article, and one draft. Each article has about 14 KiB of HTML and 28 KiB in its full JSON representation. No health-check requests are included in the measured workload.

Docker Desktop provided an 8-vCPU, approximately 8-GiB environment. The app had two workers, 2 CPUs and 768 MiB; PostgreSQL had 1 CPU/512 MiB; Redis had 0.5 CPU/128 MiB with a 96-MiB data limit. All services shared the same physical machine. Redis had no published host port. Other existing Docker projects were preserved.

The offered workload was 80% detail reads, 10% article lists, and 10% profiles. Final capacity probes used 1,000 preallocated k6 workers and discarded response bodies after receipt to reduce generator overhead. This worker pool is a test-harness setting, not a claim about concurrent users. The final verification waits for application readiness and requires every setup request to succeed. Setup traffic is excluded from the table.

Pass means p95 <500 ms, errors <1%, and zero dropped iterations. Requests include successful responses and measured failures. “Offered RPS” is the arrival rate; raw k6 throughput averaged across setup and graceful completion is retained in the evidence and is not interchangeable with that rate.

## Read results

| Variant and offered load | Measured requests | p95 ms | p99 ms | Failures | Dropped | Result |
|---|---:|---:|---:|---:|---:|---|
| Baseline · 160 RPS · 60 s | 9,601 | 10.24 | 36.40 | 0 (0.00%) | 0 | Pass |
| Redis · 160 RPS · 60 s | 9,601 | 5.81 | 21.83 | 0 (0.00%) | 0 | Pass |
| Baseline · 400 RPS · 60 s | 24,001 | 2530.39 | 3000.96 | 681 (2.84%) | 0 | Fail |
| Redis · 400 RPS · 60 s | 24,000 | 196.07 | 765.04 | 0 (0.00%) | 0 | Pass |
| Redis · 600 RPS · 30 s | 17,406 | 672.01 | 2534.09 | 64 (0.37%) | 594 | Fail |
| Candidate, cache disabled · 400 RPS · 30 s | 11,972 | 3001.19 | 3002.65 | 2,249 (18.79%) | 28 | Fail |

The 160-RPS pair used the earlier 200-worker generator configuration and is compared only within that pair. The 400-RPS pair used the larger pool. All earlier attempts remain in the evidence, including shorter successful runs and longer runs with dropped iterations. One capacity attempt included 14 setup connection failures while the server was starting; its measured workload had no failed checks. The final readiness-gated verification removes that startup ambiguity. The 600-RPS attempt is retained despite its failure; its measured-phase failures are reported above separately.

Successful 400-RPS runs had p95 values ranging from 38.42 to 196.07 ms, which also shows the variability of this local environment. The table uses the readiness-gated verification, not the fastest observation. This supports a faster read path under the tested workload. It does not establish 400 RPS as an absolute maximum, guarantee 24,000 successful requests every minute on AWS, or prove a sustained long-duration production limit. The cache-disabled candidate also failed at 400 RPS, but the short, variable local runs do not support a precise attribution of every gain to Redis versus response serialization. A production comparison must use the actual dataset and include the AWS request path.

## Resource observations at 400 RPS

CPU is reported in observed core equivalents; 1.0 means approximately one fully used CPU core. App allowance was 2.0. Memory is the peak sampled Docker working set, not a provisioned minimum.

| Component | Baseline average CPU / peak MiB | Redis candidate average CPU / peak MiB |
|---|---:|---:|
| App | 1.90 / 395.2 | 0.76 / 361.6 |
| PostgreSQL | 0.50 / 118.4 | 0.02 / 65.1 |
| Redis | 0.01 / 33.8 | 0.13 / 49.2 |

Redis was idle during the baseline. Its additional memory cost is included above. Lower PostgreSQL CPU is consistent with the correctness test proving that warmed HTTP and MCP lookups execute no SQL. Background invalidation polling still queries PostgreSQL independently of cache hits.

## MCP retrieval, complete chatbot answers, and writes

The tool test uses the actual in-process FastMCP client/server path used by the visitor agent. Baseline and hit columns are medians of 30 repeated calls; the candidate miss column is the median of 20 forced misses. First-call initialization is retained in raw results but excluded from these medians.

| Tool | Baseline ms | Redis hit ms | Redis miss ms |
|---|---:|---:|---:|
| `get_project` | 7.30 | 3.95 | 8.90 |
| `get_engineering_background` | 56.95 | 5.75 | 61.66 |
| `get_skill_evidence` | 23.70 | 4.22 | 28.86 |

Six alternating live-Gemini pairs all returned answers. Median complete response time was **5.29 s before and 5.11 s after**. This exploratory sample mixed initial/warm requests and was not a fully isolated provider experiment; an early UI probe also invalidated content. It does **not** establish a significant end-to-end chatbot improvement. The controlled tool benchmark demonstrates the reusable-data benefit; Gemini selection and answer generation remain the dominant, variable stages. No model responses were cached.

The serial write guardrail completed without errors. Median update latency was **8.91 → 12.30 ms**, with p95 **10.66 → 22.40 ms**. Invalidation adds work after commit; this change does not claim faster writes or a maximum write RPS.

The [controlled public-content chatbot evaluation](Chatbot%20Response%20Latency%20-%20Local%20Evaluation.md) follows up on the exploratory sample above. It separates Gemini routing, MCP retrieval, and answer generation, evaluates streaming and thinking settings, and records quality issues. Its different dataset and protocol must not be pooled with the synthetic results here.

## Correctness and scope

- Backend suite: **205 passed, 21 skipped**. Skips cover explicit live-model/image opt-ins and host-Docker-only tests; they are listed in the raw log. Eight targeted cache/runtime-grant tests were rerun after adding the ORM representation of the outbox table.
- Frontend: **69 tests passed** and the production build succeeded. Existing bundle-size/dynamic-import warnings remain.
- Alembic: upgrade/check and downgrade/upgrade/check passed against the disposable test database.
- Cache tests cover zero SQL on a warmed HTTP/MCP lookup, argument defaults, public evidence filtering, failed fills, rollback, durable retry, and stale in-flight fill rejection.
- Real SSE/API probe: six listeners received a committed update; the refreshed article was current and a stale-revision write was rejected.
- Desktop/mobile browser check uses real SSE through frontend Nginx, with a fixed chat answer solely for UI verification. It observed zero page reloads, one chat request, preserved answer/input state, and no JavaScript errors.
- Redis was actually stopped: reads fell back to PostgreSQL, a write committed, 1 pending invalidation(s) survived, and retry drained them after restart in approximately 1.67 s (including container restart time).

An external stateful HTTP MCP probe returned “Session terminated” with two workers. The cause was not established here; this iteration leaves that external transport unchanged. The visitor chatbot's in-process MCP path was tested separately.

**Decision:** keep the implementation local for review. The read-path improvement is supported; a significant improvement in the complete chatbot answer is not yet demonstrated. The lab does not alter production, existing projects, GitHub workflows, or Grafana dashboards.

## Evidence

Raw k6 summaries, resource samples, test logs, source hashes, live-Gemini traces, and browser evidence are under [the evidence folder](evidence/2026-10-21-local-redis/measurement-summary.json). Browser screenshots: [desktop](evidence/2026-10-21-local-redis/sse-desktop.png), [mobile](evidence/2026-10-21-local-redis/sse-mobile.png). See [LOCAL-LAB.md](LOCAL-LAB.md) for reproduction.

Method references: [k6 arrival-rate allocation](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/arrival-rate-vu-allocation/) and [reducing generator overhead](https://grafana.com/docs/k6/latest/testing-guides/running-large-tests/).
