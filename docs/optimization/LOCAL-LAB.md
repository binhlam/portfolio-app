# Reproduce the local Redis experiment

This lab uses a separate Compose project, disposable PostgreSQL storage, synthetic records, and loopback-only API ports. It does not connect to production PostgreSQL, S3, SNS, or AWS. Live chatbot comparisons optionally call the configured Gemini API. The initial sample uses synthetic public content; the later controlled evaluation uses a separate database containing a frozen copy of public portfolio data.

## Preparation

Run from the repository root. Docker Desktop must be available.

```sh
mkdir -p .local/baseline .local/results
# The recorded pre-optimization code snapshot:
git archive afe24120758725f1876f6fdb12f270213c6126cf | tar -x -C .local/baseline
# Reuse/build a backend dependency image. Both variants use the same lab image.
docker build -t portfolio-backend:latest backend
docker build -t portfolio-cache-lab:local -f backend/scripts/cache_lab/Dockerfile .
```

Create `.local/lab.env` with `GEMINI_MODELS` set to a model available to your account. Add `GEMINI_API_KEY` only if running the live chatbot comparison. The file is ignored by Git; do not put production database, AWS, or media settings in it. An empty API key is enough for read, write, MCP, and SSE tests. `GEMINI_MODELS` controls the shared order for both agents. The selected default is Gemini 3.8 Flash followed by 3.6 Flash. See the Gemini 3.8 evaluation note for the tested local order and failover limits.

```sh
docker compose -f compose.cache-lab.yml up -d db redis
docker compose -f compose.cache-lab.yml run --rm --no-deps candidate alembic upgrade head
docker compose -f compose.cache-lab.yml run --rm --no-deps candidate python -m scripts.cache_lab.seed
```

The seed script refuses to run outside the `cache_lab` database. Its fixed admin cookie is a disposable lab fixture and must never be used in production. Twenty-two records are public, one is archived, and one is a draft. Each article has approximately 14 KiB of HTML, also represented in structured sections; the full JSON record is approximately 28 KiB.

## Read comparison

Run variants sequentially. Keep builds, test suites, and other load tests idle during measurement. The app has two workers, a 2-CPU limit, and a 768 MiB memory limit. PostgreSQL has 1 CPU/512 MiB; Redis has 0.5 CPU/128 MiB. These containers share Docker Desktop's host resources; this is not an EC2 simulation.

```sh
docker compose -f compose.cache-lab.yml --profile baseline up -d baseline
python3 backend/scripts/cache_lab/run_load.py baseline --rates 160 400 --duration 60s
docker compose -f compose.cache-lab.yml stop baseline

docker compose -f compose.cache-lab.yml up -d candidate
python3 backend/scripts/cache_lab/run_load.py candidate --rates 160 400 --duration 60s
```

The load generator uses a constant arrival rate and 1,000 preallocated workers and discards response bodies after receipt. Its workload is 80% article detail, 10% list, and 10% profile. Setup warms the endpoints. `http_req_duration{phase:measured}` excludes setup; measured request counts come from completed iterations. Raw `http_reqs` also includes 24 setup requests and must not be presented as the measured count. Resource samples include the load generator in the final runs. Earlier calibration runs used 200 workers and retained response bodies; their raw results remain available. A dropped iteration means the requested test rate was not sustained; it does not, on its own, identify the server bottleneck. See [k6 allocation guidance](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/arrival-rate-vu-allocation/) and [generator memory guidance](https://grafana.com/docs/k6/latest/testing-guides/running-large-tests/).

`uncached` is an optional control: candidate code with Redis disabled. It helps separate cached reads from the cheaper JSON response path introduced with the query layer.

## Data retrieval, writes, and correctness

```sh
# Execute inside each running variant; this uses the chatbot's real in-process MCP transport.
docker compose -f compose.cache-lab.yml exec -T candidate python - < backend/scripts/cache_lab/tool_bench.py

docker compose -f compose.cache-lab.yml run --rm --no-deps -e TARGET=http://candidate:8000 candidate python -m scripts.cache_lab.write_bench
docker compose -f compose.cache-lab.yml run --rm --no-deps candidate python -m scripts.cache_lab.functional_probe
```

Stop application workers before `CACHE_LAB=1 pytest tests/integration/test_query_cache.py`; otherwise their background delivery workers can consume the pending records that the tests deliberately inspect. The broader PostgreSQL suite requires a separate migrated database ending in `_test`, passed as `PORTFOLIO_TEST_DATABASE_URL`. Never point it at personal or production data.

`chat_bench.py` sends six paired, alternating baseline/candidate requests to live Gemini and writes detailed results under `/results`; mount `.local/results` there when running it. Both variants must be running for that probe. Keep the data unchanged during a formal comparison and report the small sample size and provider variability.

For UI verification, build the frontend and start the `ui` profile. It serves the compiled frontend through the repository's Nginx configuration on `127.0.0.1:18083`, including the unbuffered SSE route. `node frontend/scripts/cache-lab-browser.mjs` checks real article updates while using a clearly labeled fixed chat answer to verify that existing chat state is preserved; that fixture is not a Gemini performance measurement.

## Cleanup and production boundary

```sh
docker compose -f compose.cache-lab.yml --profile baseline --profile analysis --profile ui down
```

This stops only the lab. Add `--volumes` only when deliberately discarding its synthetic database. The implementation and measurements do not deploy production. Before a later deployment, review the migration, runtime grants, Redis network/memory settings, and SSE delivery through the actual public gateway; then repeat the fixed-rate comparison on AWS.
