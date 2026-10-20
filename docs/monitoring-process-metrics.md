# FastAPI process metrics

## Why the RAM panel was empty

The Docker backend runs Gunicorn with two Uvicorn workers and sets
`PROMETHEUS_MULTIPROC_DIR`. Its `/metrics` endpoint previously exposed only
`MultiProcessCollector`: HTTP/Agent counters and histograms were available, but
Prometheus Python's default process collector was not part of that registry.
Consequently `process_resident_memory_bytes` (and CPU/FD metrics) did not exist.
An `up` value of 1 established scrape availability, not process metric coverage.

The missing RSS metric was reproduced on local Docker and directly confirmed in
production's public `/metrics` response on 20 October 2026. Production Grafana's
RAM and CPU/FD panels also displayed No data. Production was not modified.

## Collection and semantics

`BackendProcessCollector` is registered alongside `MultiProcessCollector` in a
fresh scrape registry. It reads Linux `/proc` for the Gunicorn master and live
descendant processes. Each series has a `pid` label; idle workers are measured,
and workers that exit or become zombies are excluded. Request counters remain
aggregated by the existing multiprocess collector. The endpoint runs in FastAPI's
thread pool so process/file reads do not block the async event loop.

RAM/VMS/FD panels sum the per-process series. CPU uses
`sum(rate(process_cpu_seconds_total{job="portfolio-backend"}[1m]))` so worker
counters are differentiated before rate calculation. These are process metrics,
not Docker/cgroup memory usage: summing RSS/VMS can count shared pages more than
once. PostgreSQL shared memory is a configured allocation, not database RSS.

## Local validation

- Regression tests cover both scraping workers, all idle workers, current memory,
  worker exit/replacement, zombies, unrelated processes, and unavailable `/proc`.
- The local Docker backend exposes three RSS series (master and two workers).
- A live local worker was gracefully terminated; Gunicorn replaced it and the
  next collection removed the old PID and included the replacement.
- Prometheus returned a positive aggregate and local Grafana displayed RAM.
- The local Grafana container's stale configuration mount was restored by
  recreating that container while retaining its existing data volume.

## Production rollout

Deploy the backend image containing this collector using the normal deployment
workflow. Restarting the old image alone cannot add the missing metric. The
existing top RAM stat already queries `sum(process_resident_memory_bytes{job="portfolio-backend"})`
and will work once Prometheus scrapes the fixed backend.

Apply the updated provisioned dashboard JSON on the monitoring host as well to
use aggregate memory/CPU/FD graphs and the clarified RSS descriptions. Reuse the
existing Grafana data volume and retain any intentional custom dashboards. No
new environment keys, AWS services, exporters, or database migrations are needed.
After deployment verify `/metrics`, the Prometheus query above, and Grafana with
a time window including the deployment; historical missing samples remain missing.

Reference: https://prometheus.github.io/client_python/multiprocess/
