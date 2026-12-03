# Portfolio

I built this portfolio to explain the backend and integration work that a CV can only mention briefly. Visitors can read project accounts and ask an AI chatbot about the published material, while an Admin Agent helps me prepare content changes for review before saving.

> [!NOTE]
> This project was developed with an AI coding agent. The Clean Architecture structure, the AWS
> architecture and the choice of components were defined by the author, and all changes were reviewed
> and approved by the author before merging.

The project also brings together the engineering work covered in my portfolio series: application and AWS architecture, AI agents connected through MCP, and performance improvements using Nginx connection reuse and Redis caching.

[Visit the portfolio](https://portfolio.lbapps.dev)

This code is published at [binhlam/portfolio-app](https://github.com/binhlam/portfolio-app), the public mirror of the private repository that runs the site. The commit history is the original one; private working records and local credentials were removed from it before publication, and deployment runs from the private repository.

## Stack and components

The local Docker Compose stack contains **7 services: 4 application services and 3 monitoring services**.

| Service | Technology | Role |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite, Ant Design, Nginx | Articles, chatbot and admin portal |
| Backend | Python, FastAPI, Gunicorn/Uvicorn | REST API, AI agents and in-process FastMCP tools |
| Database | PostgreSQL 16, SQLAlchemy, Alembic | Content, admin sessions, proposals and visitor chat history |
| Cache | Redis 7 | Reuse public queries and tool results; distribute article-update events |
| Metrics exporter | PostgreSQL exporter | Database metrics |
| Metrics store | Prometheus | Collect application, Redis and database metrics |
| Dashboards | Grafana | Central monitoring hub |

Both AI features use the Claude API (Anthropic), with configurable model fallback. Each agent can have its own models and effort level (`VISITOR_ANTHROPIC_MODELS`, `ADMIN_ANTHROPIC_MODELS`): the visitor chat answers with Claude Sonnet 5.5 at low effort and falls back to Claude Haiku 5.5, while the Admin Agent prepares edits with Sonnet 5.5 and falls back to Sonnet 5. The model sits behind an application port, so the provider is one outbound adapter. [Langfuse](docs/agent-observability.md) records each agent request with its model calls, tokens, cost and tool calls; the admin menu opens it under Agent Observability. The admin portal also provides visitor analytics, chat history and access to the diagram library.

Both agents run bounded tool loops. The chatbot may take up to three lookup rounds of up to three read-only calls each, validated before dispatch; after the last round it must answer from the evidence it has. The Admin Agent can delegate a self-contained task to a `researcher` (read-only tools) or `content_editor` (reads plus article preparation) sub-agent. Sub-agents work in the same review draft, cannot delegate further and share one token, tool-error and delegation budget per request. Prompts keep a stable prefix (instructions, then tool definitions, then request data) so the provider can reuse it from its prompt cache; cached prompt tokens appear in the chat trace and in `admin_agent_tokens_total{token_type="cached_prompt"}`.

## Architecture

### System architecture

[![AWS system architecture](docs/architecture/portfolio-system-architecture.svg)](docs/architecture/portfolio-system-architecture.png)

The public Nginx gateway forwards traffic to the private EC2 host, where the application, PostgreSQL, Redis and monitoring run. S3/CloudFront serve media; CloudWatch handles logs, SNS emails host alerts, and the pipeline reports deployments to Slack.

[Full-size image](docs/architecture/portfolio-system-architecture.png) · [Editable source](docs/architecture/portfolio-system-architecture.puml)

### Software architecture

[![Software architecture](docs/architecture/portfolio-software-architecture.svg)](docs/architecture/portfolio-software-architecture.png)

HTTP routes and MCP tools share application use cases through **Clean Architecture / Ports and Adapters**. The core owns domain rules and interfaces; PostgreSQL, Redis and AI adapters implement those interfaces. Admin Agent changes require explicit approval.

[Full-size image](docs/architecture/portfolio-software-architecture.png) · [Editable source](docs/architecture/portfolio-software-architecture.puml)

## Run locally

Install Docker with Docker Compose, then clone the repository:

```bash
git clone https://github.com/binhlam/portfolio-app.git
cd portfolio-app
cp .env.example .env
```

In the root `.env`, set your `DB_PASSWORD` and `GRAFANA_ADMIN_PASSWORD`. Keep `APP_ENV=local` and `DB_HOST=db`, and use these settings for local storage and caching:

```dotenv
MEDIA_STORAGE_MODE=repository
USE_S3_MEDIA=false
CDN_BASE_URL=
REDIS_URL=redis://redis:6379/0
GRAFANA_ANONYMOUS_ENABLED=false
```

Add `ANTHROPIC_API_KEY` to enable the AI features. Ordinary browsing works without it, and this local setup does not need AWS credentials.

```bash
docker compose build

# Optional: enable local-only admin sign-in before starting the app.
docker compose run --rm --no-deps -v "$PWD:/workspace" -w /workspace \
  backend python backend/scripts/configure_docker_local_admin.py

docker compose up -d db redis
docker compose run --rm backend alembic upgrade head

# Optional, for a fresh local database: import the bundled project content.
docker compose run --rm backend python scripts/seed.py

docker compose up -d
```

Open the [website](http://localhost), [admin portal](http://localhost/admin), [API docs](http://localhost:8000/docs) or [Grafana](http://localhost:3000). Grafana uses the credentials from `.env`. Stop the stack with `docker compose down`; database volumes are retained.

## Deployment

On AWS, a public EC2 Nginx gateway forwards requests to the Docker application on a private EC2 instance. S3 and CloudFront handle media, CloudWatch collects container logs, and Grafana provides monitoring.

[GitHub Actions](.github/workflows/deploy.yml) checks the frontend, backend and infrastructure. After successful checks on `main` or `production`, the configured deployment connects through the SSH gateway, builds images, applies migrations and starts the production containers. The pipeline posts each stage to Slack through [`notify-slack.sh`](.github/scripts/notify-slack.sh): checks running for a pull request, their result, the merge, the start of the deployment and its outcome.

After each push to `main`, the [mirror workflow](.github/workflows/mirror.yml) rebuilds a filtered copy of the history with `git-filter-repo`, scans it against a list of forbidden patterns and pushes it to the public mirror as a fast-forward. The filter rules are in [`.github/mirror`](.github/mirror); the workflow needs the `MIRROR_DEPLOY_KEY` and `MIRROR_GUARD_PATTERNS` secrets.

See [production Compose](docker-compose.prod.yml), [runtime configuration](docs/runtime-configuration.md) and the [admin workspace guide](docs/admin-review-workspace.md) for setup details.

## Development process

Changes are implemented by an AI coding agent and reviewed and merged by the author. The steps of a working session, the task states and the limits of the agent are described in [docs/process](docs/process/README.md); [the runbook](docs/runbook.md) has the commands to run, check, release and roll back. `scripts/check.sh` runs the same checks as CI on a local machine.

## License

The code is released under the [MIT License](LICENSE). The portfolio articles, images and diagrams describe the author's own work and are not covered by that license.
