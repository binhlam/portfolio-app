# Portfolio

A portfolio website for my academic and professional projects, with an About page and an AI assistant for questions about the published material. Each case study explains the problem, my contribution, the implementation and its outcomes.

Project and profile content is stored in PostgreSQL. Admin pages support editing, archiving and ordering projects, updating the profile, configurable visitor dashboards and the diagram library. The Admin Agent prepares changes in a persistent review wizard; chat refinements update the candidate and only explicit Approve applies it. See the [current admin workspace contract and deployment checklist](docs/admin-review-workspace.md).

## Technology

| Component | Technology | Purpose |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite, Ant Design | Project browsing, article reading, chat and admin pages |
| Backend | Python, FastAPI | HTTP endpoints and application coordination |
| Persistence | PostgreSQL, SQLAlchemy, Alembic | Content storage, database access and schema migrations |
| Portfolio assistant | Google Gemini API, FastMCP | Tool selection, portfolio retrieval and answer generation |
| Local hosting | Docker Compose, Nginx, Gunicorn/Uvicorn | Run the services and proxy requests to the backend |

## Architecture

![Portfolio high-level architecture](docs/architecture/portfolio-high-level.png)

[PlantUML source](docs/architecture/portfolio-high-level.puml) · [SVG](docs/architecture/portfolio-high-level.svg) · [Edit in PlantUML](https://editor.plantuml.com/uml/TLVjRXit5lq_Jq6uFpR5HfOjor_J8gWiMuc1tKIDt02BTL5GC_I8AugSaXpRwYB0FiI-o_xVH-cJz5oI8uqbDp-2ySpbkL_d7bxzu3otlbcfx2zit5Whj6ToLIknmXFtqkYtp8f7APv4oGP7WxFUyL7lwFAGVJIiiAA4bUJACMu5axfGJIdAmymjfQwvvIisvyMoigRHvTWeOzata-F9wMJSiN0BNfedgIls023H-LAA1zueFp7QV-GhmMPSkvcmyk5rcvdyJR3ZqzS_9k_75uEhuNd7P6IjUKeV1zTdvnVZtOzRwC7kfxk5B9PQECUE3qyw7mkpger6QMP-hGJgLtYkAzNDBPIaC5OBoxhnQ5CA9seswEPXkLxIovFkongLvPNuSnV9u6gt0pUZoN1ozOgXiQMmoUXqU74w6kuRTMev60wlpgzUItlFvVN5pNZokcdNwSdWxEhokDj0xlcSkzTok9vC1gzPTl4k1sU3qNN7YXVUsFteBYSdDsTxPbsauSNe_FpoHP_yVbIJoUHqFDorwk9SNux6BrhhfLTYGx51zt1PItPySfGjP2cOyy8AuzUroC8HDZNMFnWb3VlzF_zb7sIrw2dnA1GciLX83puqLjphxnrmy-FXktQuhqsn1EUSy4tD_ly_famb2uvZTQtmG1E_xOxxla_dtsNUrCmRDZVU6qGcYM-mpB9GAdRmHJf93tt6ovNK1umxrZXXs-ytpuXVmytVnrDMA0diU_t6r0J2rRV1NYIRB56D7LnXnW12OI8Szba03IxkK8LPOMNjsMmwEc3_pjWsP7OmRUR896UrDVz2c8w2ibuMIj3ZQ6uQ-1ulkCyP1EL9M7hjJ6EBO22UHT64CdZB2vHmH1dbyA0zuVTPQ2W9LfzyF4Xq0ouG-HfUNCnTPbypccLsCB7XO1a0kDGndu-LrCyilpYAgPT8ToSDADsZe0JPNraTKe8meopkNa-jULwpFgzbdx3wgwAE3wNa5QZZ-W6r9ZF4iQqd7lOYcN3dHzDRYkNeY5wyRxGaPK9IFps6fxqIVxYxcvA4UOhcyytihbkUm81kHUxrUsEWJO5hcjAnyf5xmLAu2Id4R8NpyELD9Vm20PBZ5wuJb0mtZry3BVfpa64qxLv_eHjYpMwl0O9iAP2c1E4Awf9OSQce-w9ORZGZ8LYZqEqFtjUVj5h3frbAGGMfXUqz6KjZin8hOzVqyc8HukMDN-o6E8t4wz03ey0AUA9g2LxIUSSV0tWOr_Y80ITcWN6TMQmnvmvPbWQXQnQobgbOw8tOTKx41aEB1Gff8mILYDSOBkg4GAeoHxaKXUYDKQptZZro9Kjg2QG0zTbEQOwel9LG5eOjeAGoRa7Y-00_JKyCYWBuvkPeSdfpZU2-xh3wnx-D589RhQciJaBN0kHdKPiW8SWjC6HlhjYlZR1jvkvNzHANM4nHEveQ2gdUw2FbI4D3C-GMedmBMTQzLFTo8nDXh99JYB1I90OIfBQq_Moo3-unS70FUBIB-XtfhEJSSh23G00tZzFM9vfj9ZCS3mQRI-nhLYZJb1jgtxRK9WMG1K6rGkXafNjXX5fwfxmAjXHh04Dh7ud_YJt1MnLXsvQyT1PRoI00c0gZ7sI5QwDaAqYNUkEYC5VHfWNOZCt1r3XVMO6U1ebklAEhQanTSUZfHe29vYIxlwIsuXFqw1UgQ_X8DuLZRxPZ-2rc02le77av8WjdArb5DiSAblCierEiXzrHWy0Gt4Pk_WhAnt96qeGk1agsmcG5YEIy2_PAF7ZOfnBbB5KbrJbhhwGzu220GNUp-Aer8Ft2zwZD75gxrUJMqkAk9gSu_H8fd6s1QBRPLbODfYNcdynIvAG_C8lAsazZZGOcEKJgKBhsJEivr2DdqqzK7OgKNYGRVCPmiVor4Sn2K6s4qSosWxkEKfK5yDOcvYXr3sW5BSf1S4hf2WEUhgat49oCp7h_r8OMtP-toQThBoaGDeE8tQQHU9b7jXA7MrrBgXVaAUMLqD-Md3JWv-xnTWr911b_mR8BQT9L5ggxHvBDrT8TjMIxgKl0wX6PqHopREgCthTrAUTaujQQiiE5q6TF5ajR0ab6KIRoq6C8us_R2pCqXXTKqInJeg9BFUrc56nsfHgH_ybAH_V5Uoi4LfhHRTXt4iVRApMRDXO_0FFj_TXFeU3VFuHIvYdV-OqO5bsNXHz5BWyz9VKaW1JcTpGPY02yf7usM2-uCjYXSClZBiIlkvhxnM4ssiWzVWmQKeRjOiXkfwcMr6jtcCrcdpP4hnfkI_ZUB6TxQuOxP9_2JX7RJ3jFd8xmutKbdqKP59zAfOGN2AQxMKIplLtWkv31F0bqs6HYB4mwAajx8xLD3FKwpD2nsBVi1_n7lx__0000)

The diagram is a historical infrastructure overview; the current Compose files define the runtime services. Public and admin pages share one React app and one FastAPI backend. Nginx serves the frontend and proxies API, MCP and private diagram requests. Both Compose configurations include PostgreSQL; local development can also use an existing PostgreSQL server.

The backend is organized around **Clean Architecture / Ports and Adapters**. Project and chat use cases depend on application interfaces; adapters connect those interfaces to PostgreSQL, Gemini and MCP. The composition root in `backend/app/bootstrap.py` wires them together.

```text
frontend/src/                  Pages, components and HTTP client
backend/app/domain/            Project and profile entities
backend/app/application/       Use cases and ports
backend/app/adapters/inbound/  FastAPI routes and FastMCP tools
backend/app/adapters/outbound/ PostgreSQL, Gemini and MCP client adapters
```

Visitors browse content through REST endpoints. The assistant uses an in-process MCP client, while the same MCP server is available over HTTP at `/mcp/`. Public retrieval excludes archived and unpublished projects.

Admin sign-in uses a Google ID token. The backend verifies it, checks the database admin role and issues an HttpOnly session cookie. Verified sessions protect admin endpoints and persist as opaque token hashes in PostgreSQL, shared across workers. Private preparation tools use a separate in-process FastMCP server; the public MCP endpoint has no admin mutation tools.

### How the assistant works

For a supported question, the backend discovers the MCP tools and asks Gemini to select one. It validates the call, retrieves the relevant portfolio data, and passes the result back to Gemini to generate an answer. The interface displays source links and an expandable execution trace.

The tools cover project lookup and search, the public profile, skill evidence and interview questions. Each request uses at most one evidence lookup and one answer-generation step. Earlier chat messages are not sent as context. Retrieval helps keep answers tied to the portfolio, but generated answers can still contain errors.

See the [MCP content and verification notes](docs/mcp-knowledge/2026-10-09/README.md) for the tool inventory and recorded checks.

## Running locally

Docker Compose runs frontend, backend, PostgreSQL and local monitoring. The ignored
repository-root `.env` is the configuration source for both Docker and native Python.
For a fresh installation copy [`.env.example`](.env.example) to `.env` and configure
actual values; for an existing installation merge missing keys without overwriting
credentials. There are no separate backend/frontend env templates or active fallbacks.

Both Compose backend services read the whole file through `env_file` with no
`environment` overrides. Python builds the database URL from `DB_HOST`, `DB_PORT`,
`POSTGRES_USER`, `DB_PASSWORD` and `POSTGRES_DB`; no `DATABASE_URL` or
`DOCKER_DATABASE_URL` is needed. Docker normally uses `db:5432`; an external database
uses its actual reachable host/port. Models, timeout, storage/CDN, monitoring, AWS
credential-provider settings and local-login values are explicitly listed in `.env`.

Set `APP_ENV=local` for local use. Development login requires explicit opt-in through
`python3 backend/scripts/configure_docker_local_admin.py`, which creates one shared
`LOCAL_ADMIN_PROXY_TOKEN` in the ignored root file. Production must set
`APP_ENV=production`, `ALLOW_DEV_ADMIN_LOGIN=false` and an empty proxy token; invalid
combinations fail Python validation rather than being silently overridden in Compose.
The login page obtains public Google Client ID from backend at runtime, so no frontend
env file or client-ID build argument is needed. See the [configuration/migration
runbook](docs/runtime-configuration.md) before the first rollout of this revision.

```bash
docker compose up -d db
docker compose build
docker compose run --rm backend alembic upgrade head
docker compose up -d
```

Open the [website](http://localhost), [API documentation](http://localhost:8000/docs) or [MCP endpoint](http://localhost:8000/mcp/). Migrations prepare the schema; they do not populate project articles.

For development without Docker, use Python 3.12+, Node.js 20+ and PostgreSQL. Keep configuration in the same root `.env`, using the actual reachable `DB_HOST`/`DB_PORT` (for a local Compose database from a native process, `127.0.0.1` and its published port). Optional `MIGRATION_DB_USER` and `MIGRATION_DB_PASSWORD` configure a separate schema owner for Alembic; runtime credentials stay unchanged. If using the limited role created by the provisioner, apply `scripts/grant_runtime_access.py --role portfolio_app` with the owner connection after migration.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
pip install --no-deps -e ".[dev]"
alembic upgrade head
cd ../frontend
npm ci
cd ..
python3 scripts/dev.py
```

The development frontend runs at `http://127.0.0.1:5173`; the backend runs at `http://127.0.0.1:8000`.

## Checks

```bash
cd backend
python -m pytest
cd ../frontend
npm test
npm run build
```

Set `PORTFOLIO_TEST_DATABASE_URL` to a separately migrated database ending in `_test` for admin integration/browser tests. Never point it at runtime content. Enable the other PostgreSQL checks with `RUN_POSTGRES_TESTS=1 RUN_ORDER_DB_TESTS=1`. `npm run test:e2e` starts isolated API/frontend test servers. Live Gemini checks additionally require `RUN_LIVE_ADMIN_TESTS=1` and configured access/quota. Exact commands and boundaries are in the admin workspace document.

The [GitHub Actions workflow](.github/workflows/deploy.yml) runs frontend, backend, PostgreSQL migration and Terraform checks. Browser acceptance tests remain available locally through `npm run test:e2e`; they are not part of the GitHub workflow. Pushes to `main` or `production` can trigger the configured AWS deployment after these jobs pass; missing SSH settings cause an explicit skip. The workflow builds and migrates before replacing application containers. Editing this repository does not itself deploy it. Limited local database roles need the explicit post-migration grants described in the admin workspace checklist.

### AWS configuration without manual SSH

Use [the single-file runtime configuration runbook](docs/runtime-configuration.md): edit the ignored root `.env` through AWS Session Manager, recreate backend using the existing image, reload Nginx and check health. No custom Apply script, Parameter Store automation or configuration-specific Terraform resources are required. Production activation has not been performed.
