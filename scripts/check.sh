#!/usr/bin/env bash
# Runs the checks that CI runs, on this machine.
#
#   scripts/check.sh          everything: lint of changed files, backend tests on a throwaway PostgreSQL,
#                             frontend unit tests, browser UI tests and the production build
#   scripts/check.sh --quick  lint, backend unit tests and frontend unit tests; no database,
#                             no browser. For use while editing; it does not replace the full run.
#
# The full run starts its own PostgreSQL 16 container on port 55432 and removes it afterwards,
# so the local development database is never touched. No model key is read: tests marked
# "live" are left out, as in CI.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
quick=0
[ "${1:-}" = "--quick" ] && quick=1

py="$root/backend/.venv/bin/python"
if [ ! -x "$py" ]; then
  echo "backend/.venv is missing. Create it once:" >&2
  echo "  cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.lock && .venv/bin/pip install --no-deps -e '.[dev]'" >&2
  exit 2
fi
if [ ! -d "$root/frontend/node_modules" ]; then
  echo "frontend/node_modules is missing. Run once: cd frontend && npm ci" >&2
  exit 2
fi

step() { printf '\n== %s\n' "$1"; }

# Lint covers the Python files this branch changed. The files that still carry older
# import-order findings are cleaned up when they are next touched.
step "backend lint (files changed against origin/main)"
changed_py="$(cd "$root" && git diff --name-only --diff-filter=d origin/main...HEAD -- 'backend/*.py'; \
  cd "$root" && git diff --name-only --diff-filter=d HEAD -- 'backend/*.py'; \
  cd "$root" && git ls-files --others --exclude-standard -- 'backend/*.py')"
if [ -n "$changed_py" ]; then
  (cd "$root/backend" && printf '%s\n' "$changed_py" | sort -u | sed 's#^backend/##' | xargs "$py" -m ruff check)
else
  echo "no Python file changed"
fi

if [ "$quick" = 1 ]; then
  step "backend unit tests"
  (cd "$root/backend" && APP_ENV=test "$py" -m pytest tests/unit -q -m "not live")
  step "frontend unit tests"
  (cd "$root/frontend" && npm run test --silent)
  printf '\nQuick checks passed. Run scripts/check.sh without --quick before opening a pull request.\n'
  exit 0
fi

container="portfolio-check-$$"
port=55432
cleanup() { docker rm -f "$container" >/dev/null 2>&1 || true; }
trap cleanup EXIT

step "throwaway PostgreSQL on port $port"
docker run -d --name "$container" -p "$port:5432" \
  -e POSTGRES_USER=portfolio_user -e POSTGRES_PASSWORD=portfolio_password \
  -e POSTGRES_DB=portfolio_test postgres:16 >/dev/null
for _ in $(seq 1 30); do
  docker exec "$container" pg_isready -U portfolio_user -d portfolio_test >/dev/null 2>&1 && break
  sleep 1
done
sleep 1

export APP_ENV=test DB_HOST=localhost DB_PORT="$port" POSTGRES_USER=portfolio_user \
  DB_PASSWORD=portfolio_password POSTGRES_DB=portfolio_test \
  ANTHROPIC_MODELS=claude-sonnet-5-5,claude-sonnet-5 RUN_POSTGRES_TESTS=1 RUN_ORDER_DB_TESTS=1 \
  PORTFOLIO_TEST_DATABASE_URL="postgresql+psycopg://portfolio_user:portfolio_password@localhost:$port/portfolio_test"

step "migrations"
(cd "$root/backend" && "$py" -m alembic upgrade head && "$py" -m alembic check && "$py" scripts/seed.py)

step "backend tests"
(cd "$root/backend" && "$py" -m pytest -q -m "not live")

step "host disk alert script"
(cd "$root" && bash infra/monitoring/disk-alert/test_disk_alert.sh)

step "frontend unit tests"
(cd "$root/frontend" && npm run test --silent)

step "frontend browser UI tests"
(cd "$root/frontend" && npm run test:ui --silent)

step "frontend build"
(cd "$root/frontend" && npm run build --silent)

printf '\nAll checks passed.\n'
