# Portfolio

A portfolio website for my academic and professional projects, with an About page and an AI assistant for questions about the published material. Each case study explains the problem, my contribution, the implementation and its outcomes.

Project and profile content is stored in PostgreSQL. Admin pages support editing, archiving and ordering projects, updating the profile, viewing visitor analytics and accessing the diagram library.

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

The diagram shows the current Docker setup. Public and admin pages share one React app and one FastAPI backend. Nginx serves the frontend and proxies API, MCP and private diagram requests. PostgreSQL runs outside Compose.

The backend is organized around **Clean Architecture / Ports and Adapters**. Project and chat use cases depend on application interfaces; adapters connect those interfaces to PostgreSQL, Gemini and MCP. The composition root in `backend/app/bootstrap.py` wires them together.

```text
frontend/src/                  Pages, components and HTTP client
backend/app/domain/            Project and profile entities
backend/app/application/       Use cases and ports
backend/app/adapters/inbound/  FastAPI routes and FastMCP tools
backend/app/adapters/outbound/ PostgreSQL, Gemini and MCP client adapters
```

Visitors browse content through REST endpoints. The assistant uses an in-process MCP client, while the same MCP server is available over HTTP at `/mcp/`. Public retrieval excludes archived and unpublished projects.

Admin sign-in uses a Google ID token. The backend verifies it, checks the database admin role and issues an HttpOnly session cookie. Session checks currently cover project ordering and private diagrams; other admin endpoints retain legacy or missing server checks. Sessions are held in each backend worker's memory, so authorization is not yet consistent across endpoints or workers.

### How the assistant works

For a supported question, the backend discovers the MCP tools and asks Gemini to select one. It validates the call, retrieves the relevant portfolio data, and passes the result back to Gemini to generate an answer. The interface displays source links and an expandable execution trace.

The tools cover project lookup and search, the public profile, skill evidence and interview questions. Each request uses at most one evidence lookup and one answer-generation step. Earlier chat messages are not sent as context. Retrieval helps keep answers tied to the portfolio, but generated answers can still contain errors.

See the [MCP content and verification notes](docs/mcp-knowledge/2026-10-09/README.md) for the tool inventory and recorded checks.

## Running locally

Docker Compose runs the frontend and backend. PostgreSQL must already be available; the Compose file does not create a database service.

Create a root `.env` with your own configuration:

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@host.docker.internal:5432/portfolio
GEMINI_API_KEY=YOUR_API_KEY
GEMINI_MODELS=YOUR_ENABLED_MODEL_ID
GOOGLE_CLIENT_ID=YOUR_GOOGLE_CLIENT_ID
```

`GEMINI_MODELS` accepts comma-separated model IDs. Keep credentials in local configuration. For the admin Google sign-in button, set the matching `VITE_GOOGLE_CLIENT_ID` in `frontend/.env` before building.

```bash
docker compose up -d --build
docker compose exec backend alembic upgrade head
```

Open the [website](http://localhost), [API documentation](http://localhost:8000/docs) or [MCP endpoint](http://localhost:8000/mcp/). Migrations prepare the schema; they do not populate project articles.

For development without Docker, use Python 3.12+, Node.js 20+ and PostgreSQL. Put backend configuration in `backend/.env`, using `localhost` as the database host.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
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

Some database tests require a separate test database. Live Gemini checks require configured access and quota.

The [GitHub Actions workflow](.github/workflows/deploy.yml) runs frontend tests/builds and backend tests/migration checks for the `production` branch. Its AWS deployment steps are placeholders, so it currently provides checks rather than a completed deployment pipeline.
