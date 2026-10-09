# Portfolio

Thai Binh Lam's local portfolio and small MCP learning demo. React + Ant Design presents one curated case study. FastAPI serves the REST API and a FastMCP endpoint. PostgreSQL stores the record; Gemini selects the read-only tool and explains its result.

## Start the existing local setup

From this repository:

```sh
python3 scripts/dev.py
```

Open **http://127.0.0.1:5173/**. The backend is **http://127.0.0.1:8000**, API documentation is **/docs**, and MCP is **/mcp/**. Press Ctrl+C in the launcher to stop both processes. Ports are fixed; the launcher does not terminate unrelated processes.

The development servers started during implementation may already occupy these ports. Stop them before starting another instance. No remote repository or hosted deployment is configured.

## Enable Gemini

Edit `backend/.env` and set `GEMINI_API_KEY` to your own Gemini API key. Keep the database connection values. Then restart the backend (or restart the launcher).

Model selection is configured only through `GEMINI_MODEL` in `backend/.env` or the process environment. The supplied environment file sets `GEMINI_MODEL=gemini-3.1-flash-lite`. There is no model selector in the UI or hard-coded runtime fallback; an unset or blank value fails startup with a settings error. A process environment value overrides the file. Change the model ID and restart the backend; no frontend rebuild is needed. Model availability and quota depend on your Google project. Presence of a key means **configured**, not proven working. The live check below verifies the full flow.

The browser never receives the key. A chat request sends the question, selected project ID, tool schema, and curated project record to Google's Gemini API. It does not upload your CV, source PDFs, job-hunting workspace, database credentials, or previous chat messages. Chat history exists only in the current browser component and disappears on reload.

## Set up on a fresh checkout

Prerequisites: Python 3.12+, Node.js 22+ with npm, and a running PostgreSQL instance. The initial implementation used Python 3.13 and PostgreSQL 14.15.

```sh
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python scripts/provision_local.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py
cd ../frontend
npm ci
cd ..
python3 scripts/dev.py
```

`provision_local.py` uses local PostgreSQL administrator authentication. It creates `portfolio`, `portfolio_owner`, and `portfolio_app`. It refuses to overwrite existing database objects or `.env`; it never resets credentials. Generated credentials are saved to `backend/.env` with owner-only file permissions. If setup is interrupted after creating that file, keep it and inspect the existing roles/database before completing the remaining steps manually.

For an existing/custom PostgreSQL installation, create a database and separate schema-owner/application accounts yourself, copy `backend/.env.example` to `backend/.env`, and set the URLs. The schema owner needs migration and seed privileges. The application account needs `CONNECT`, schema `USAGE`, and `SELECT` on the migrated tables; it does not need writes or superuser privileges. Grant it access to tables created by future migrations through the schema owner's default privileges. Migrations are explicit, never run automatically at API startup.

`seed.py` upserts the curated record by ID. Run it intentionally after editing `backend/data/projects.json`; it will replace that record's content while leaving unrelated records alone. Schema changes belong in Alembic migrations. Never run a downgrade against data you want to retain.

## Verify

```sh
cd backend
.venv/bin/pytest -q
RUN_POSTGRES_TESTS=1 .venv/bin/pytest -q
.venv/bin/python scripts/smoke.py
# Requires a configured key and a restarted, running backend; calls Google:
.venv/bin/python scripts/smoke.py --live
cd ../frontend
npm test
npm run build
```

The default tests use fake model responses only inside tests. The application itself has no mock-chat fallback. The PostgreSQL tests are read-only and expect the documented seed. The smoke check uses the real MCP HTTP endpoint and compares its result with REST. `--live` asks “What did Binh build in this project?” and saves the actual answer and trace to `.local/live-demo.json`, which is ignored by Git.

## Design and architecture

See [the implementation decisions](docs/decisions.md), [architecture and request flow](docs/architecture.md), and [content provenance](docs/content-provenance.md).

```text
frontend/src/
  app/                     React setup and Ant Design theme
  features/portfolio/      Project feed, article, and About page
  features/chat/           Independent questions and expandable traces
  shared/api/              Typed HTTP boundary
  styles/                  Responsive Medium-inspired layout
backend/app/
  domain/                  Plain Python project entity
  application/ports/       Repository, model, and tool interfaces
  application/use_cases/   GetProject, ListProjects, AnswerProjectQuestion
  adapters/inbound/        REST routes and MCP handlers
  adapters/outbound/       PostgreSQL, Gemini, and MCP client
  bootstrap.py             Dependency construction and application lifecycle
backend/migrations/        Explicit schema history
backend/data/              Curated seed, not the runtime data source
backend/tests/             Use-case, boundary, protocol, and database checks
```

The app is bound to loopback for local use. Before a public deployment, add deployment-specific authentication/abuse controls for paid chat, HTTPS, production origins, managed secrets, and an appropriate database setup. Public hosting, authentication, a CMS, Redis, general portfolio search, and multi-turn memory are outside this first milestone.


## Diagram library

Open `/diagrams/index.html` after signing in as admin. The admin menu also has a Diagram Library link. HTML, manifest and editable sources are served privately by FastAPI; only article PNGs remain public. See [access and deployment notes](docs/diagram-library-access.md).
