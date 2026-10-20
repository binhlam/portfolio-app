# Request-path observability

Scope: instrumentation only. Worker count, pool limits, query logic, locking,
payloads, caching, proxy buffers, and instance sizes are unchanged.

## Correlation and timing

The public proxy validates a 32-character lowercase hexadecimal `X-Request-ID`,
or generates one. Both proxies forward it; FastAPI echoes it. A bounded
`X-Load-Test-Run` is logged but is never a Prometheus label. Logs omit cookies,
authorization, query strings, article content, SQL text, and SQL parameters.

For each transaction, the backend sets PostgreSQL's transaction-local
`application_name` to `portfolio:<request_id>`. This allows a `pg_stat_activity`
wait sample to be joined to the request; PostgreSQL clears it at transaction end.
This adds one small SQL statement per transaction and its cost is included in
SQL and request timings. It is instrumentation overhead, not an optimization.

- `app`: ASGI entry to final application response; excludes queues before ASGI.
- `db_pool_acquire`: acquiring from the pool, including creating a physical
  connection; excludes pre-ping. It is not pure queue wait.
- `db_sql`: cursor execution including the request-label statement; excludes
  later ORM result materialization.
- `db_advisory_lock`: execution of the advisory-lock statement including waiting.
- `db_flush_commit`: ORM flush plus commit, not PostgreSQL commit alone.
- `db_transaction`: session transaction lifetime, including the nested work above.
- Proxy request/upstream connection/header/full-response timings use Nginx's
  built-in timing variables. They are nested and must not be summed.

The app also measures inflight requests, checked-out pool connections, and
event-loop scheduling lag. Existing process metrics provide per-PID CPU.
Metrics labels are bounded method, route template, stage, status, and proxy role.
Request IDs and run IDs belong only in logs.

## Deployment

The production Compose file adds a private-network-only timing exporter and a
shared log directory `/opt/monitoring/portfolio-timing` for the private proxy.
Create that directory before deployment. No public exporter port is published.
The exporter uses the already built backend image and Python's standard library.

On the edge host, install `infra/monitoring/request-timing/nginx-http.conf`
under Nginx's HTTP-context include directory and `proxy_exporter.py` under a
dedicated service directory. Run the exporter on loopback port 9114 with role
`edge`, reading `/var/log/nginx/portfolio-timing.jsonl`.

Add to the Portfolio server only:

```
access_log /var/log/nginx/portfolio-timing.jsonl portfolio_timing if=$portfolio_observe;
```

Forward `X-Request-ID: $portfolio_request_id` and
`X-Load-Test-Run: $portfolio_run_id` in its existing application location.
Hide the upstream X-Request-ID response header and add the validated edge ID
with `always`, so proxy-generated failures also have an ID.

Expose the loopback exporter's `/metrics` through an exact-match HTTPS location
`/internal-observability/metrics`, restricted with `allow <private-app-IP>; deny all;`.
Scrape the edge's private address with TLS verification and
`server_name: portfolio.lbapps.dev`. Keep all existing security-group rules.
Validate Nginx before reload and verify external access to the metrics path is 403.

Add Prometheus jobs `portfolio-edge-timing` and `portfolio-private-timing` with
5-second scrapes; do not replace existing jobs. Reload Prometheus. The existing
Grafana file provider discovers `request-path.json`; its UID is
`portfolio-request-path`. Confirm all targets and panel queries return real data.

Rotate both timing files daily or at 20 MiB with retained compressed copies,
`copytruncate`, and mode 0644. The exporter handles inode changes and truncation;
counters restart when its process restarts. Dashboard rates tolerate resets.
During an active diagnostic run, collect raw logs before rotation and record
exporter/container restarts. Do not interpret an exporter restart as zero traffic.

## Tests and experiments

Unit tests cover correlation, secret exclusion, exception cleanup, and safe IDs.
The PostgreSQL test checks pool/SQL/lock/commit measurements and proves the
transaction label does not leak to a later borrower.

Use a fixed deployed commit. Keep deployments and builds outside test windows.
Reproduce public reads at 20 then 30 requests/second and isolated archived-draft
updates at 5 then 10 writes/second. Preallocate enough execution workers; one
write worker owns one synthetic draft. Record request IDs, full k6 timing phases,
status, response bytes, offered/completed rates, drops, and database revision
readback. Never retry a timed-out write without determining whether it committed.

Use correlated individual requests, not differences between unrelated quantiles.
If external time is high while both proxy and application times remain low,
investigate the client/network boundary. If proxy upstream time is high but ASGI
time is low, investigate pre-ASGI waiting. Only change an application or
infrastructure setting after reporting the evidence and obtaining the user's
next instruction.
