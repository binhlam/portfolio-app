import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.adapters.inbound.http.routes import create_router
from app.adapters.inbound.mcp.server import create_mcp_server
from app.adapters.outbound.ai.claude import ClaudeAdminAgentModel, ClaudeClient, ClaudeLanguageModel
from app.adapters.outbound.ai.resilient_gemini import PinnedGeminiLanguageModel
from app.adapters.outbound.mcp.client import MCPToolGateway
from app.adapters.outbound.metrics.process_metrics import BackendProcessCollector
from app.adapters.outbound.observability.langfuse_observer import (
    ObservedAdminAgent,
    ObservedChat,
    ObservedGateway,
    create_agent_observer,
)
from app.adapters.outbound.metrics.request_timing import (
    ObservedPool,
    RequestTimingMiddleware,
    instrument_engine,
    observe_event_loop,
)
from app.adapters.outbound.persistence.repository import (
    PostgresProfileRepository,
    PostgresProjectRepository,
)
from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.application.use_cases.answer_project_question import AnswerProjectQuestion
from app.application.use_cases.profile import GetProfile
from app.application.use_cases.resilient_chat import ResilientChat
from app.application.use_cases.projects import (
    GetProject,
    ListProjects,
    ReorderProjects,
    SaveProject,
)
from app.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        poolclass=ObservedPool,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000"},
    )
    instrument_engine(engine)
    from app.adapters.outbound.cache.redis_queries import RedisQueries
    from app.adapters.outbound.persistence.cache_session import ContentSession
    from app.application.ports.query_cache import UncachedQueries

    cache = RedisQueries(settings.redis_url.get_secret_value(), engine, settings.cache_ttl_seconds) if settings.redis_url.get_secret_value() else None
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=ContentSession,
                                 info={"query_cache": cache})
    repository = PostgresProjectRepository(sessions)
    profile_repository = PostgresProfileRepository(sessions)
    get_profile = GetProfile(profile_repository)
    get_project = GetProject(repository)
    list_projects = ListProjects(repository)
    save_project = SaveProject(repository)
    mcp = create_mcp_server(get_project, list_projects, get_profile, cache=cache)
    mcp_http = mcp.http_app(path="/")
    # Each agent has its own model order (VISITOR_/ADMIN_GEMINI_MODELS, falling back to
    # GEMINI_MODELS) and an optional thinking level per model. The first spec for a name wins.
    visitor_levels: dict[str, str | None] = {}
    for name, level in settings.visitor_model_specs:
        visitor_levels.setdefault(name, level)
    admin_levels: dict[str, str | None] = {}
    for name, level in settings.admin_model_specs:
        admin_levels.setdefault(name, level)
    models_list = list(admin_levels)
    chat_model_names = list(visitor_levels)
    # Langfuse agent observability; a no-op without LANGFUSE_PUBLIC_KEY/LANGFUSE_SECRET_KEY.
    agent_observer = create_agent_observer(
        settings.langfuse_public_key,
        settings.langfuse_secret_key.get_secret_value(),
        settings.langfuse_base_url,
        settings.app_env,
    )
    # Environment order defines primary and standbys; never choose a model by name here.
    claude = None
    if settings.ai_provider == "anthropic":
        # One Claude model; ResilientChat still bounds the turn and applies its cooldown.
        claude = ClaudeClient(
            settings.anthropic_api_key.get_secret_value(),
            settings.anthropic_model,
            settings.chat_provider_timeout_seconds,
        )
        chat_model_names = [settings.anthropic_model]
        chat_models = [(settings.anthropic_model, ClaudeLanguageModel(claude))]
        ai_configured = claude.configured
    else:
        chat_models = [
            (
                name,
                PinnedGeminiLanguageModel(
                    settings.gemini_api_key.get_secret_value(), name,
                    settings.chat_provider_timeout_seconds,
                    visitor_levels[name],
                    agent_observer,
                ),
            )
            for name in chat_model_names[:settings.chat_model_attempts]
        ]
        ai_configured = bool(settings.gemini_api_key.get_secret_value().strip())
    # The visitor policy allows its public lookup arguments (keywords, project IDs) in traces.
    public_gateway = ObservedGateway(
        MCPToolGateway(mcp, cache_discovery=True), agent_observer, include_arguments=True
    )
    answer = ObservedChat(ResilientChat(
        [(name, AnswerProjectQuestion(model, public_gateway)) for name, model in chat_models],
        total_timeout=settings.chat_total_timeout_seconds,
        cooldown_seconds=settings.chat_model_cooldown_seconds,
    ), agent_observer)
    media_storage = MediaStorageAdapter(
        use_s3=settings.is_s3_media_enabled,
        s3_bucket_name=settings.s3_bucket_name,
        aws_region=settings.aws_region,
        s3_endpoint_url=settings.s3_endpoint_url,
        cdn_base_url=settings.cdn_base_url,
    )

    from app.adapters.inbound.http.admin_agent_routes import create_admin_agent_router
    from app.adapters.inbound.mcp.admin_agent_tools import create_admin_agent_tools
    from app.adapters.outbound.ai.admin_agent_gemini import AdminAgentGeminiAdapter
    from app.adapters.outbound.alert.sns_alert import SnsAlertAdapter
    from app.adapters.outbound.metrics.admin_agent_metrics import PrometheusAgentMetricsRecorder
    from app.application.use_cases.admin_agent import AdminAgentUseCase

    sns_alert_adapter = SnsAlertAdapter(
        topic_arn=settings.sns_topic_arn,
        aws_region=settings.aws_region,
    )
    from app.adapters.inbound.http.admin_session import PostgresAdminSessions
    from app.adapters.outbound.admin_effects import AdminEffectDispatcher
    from app.adapters.outbound.persistence.admin_workspace import PostgresAdminWorkspaceStore

    admin_store = PostgresAdminWorkspaceStore(
        sessions,
        {
            "grafana_url": settings.grafana_public_url,
            "media_storage_mode": media_storage.storage_mode,
            "cdn_configured": bool(settings.cdn_base_url),
            "s3_bucket_configured": bool(settings.s3_bucket_name),
            "ai_provider": settings.ai_provider,
            "ai_configured": ai_configured,
            "google_login_configured": bool(settings.google_client_id),
            "sns_configured": bool(settings.sns_topic_arn),
        },
    )
    dispatcher = AdminEffectDispatcher(sessions, media_storage, sns_alert_adapter, admin_store)

    from app.adapters.outbound.metrics.admin_tracing import (
        TracedAdminAgent,
        TracedAdminGateway,
        create_admin_tracer,
    )

    trace_provider, admin_tracer = create_admin_tracer()

    def admin_gateway(workspace, attachment):
        # Admin tool arguments can hold draft text, so Langfuse sees tool names and statuses only.
        return ObservedGateway(
            TracedAdminGateway(
                MCPToolGateway(create_admin_agent_tools(workspace, attachment)), admin_tracer
            ),
            agent_observer,
            include_arguments=False,
        )

    if claude is not None:
        admin_agent_model = ClaudeAdminAgentModel(
            ClaudeClient(
                settings.anthropic_api_key.get_secret_value(),
                settings.anthropic_model,
                settings.model_timeout_seconds,
            )
        )
    else:
        admin_agent_model = AdminAgentGeminiAdapter(
            api_key=settings.gemini_api_key.get_secret_value(),
            models=models_list,
            timeout_seconds=settings.model_timeout_seconds,
            thinking_levels=admin_levels,
            observer=agent_observer,
        )
    agent_metrics = PrometheusAgentMetricsRecorder()
    admin_agent_use_case = AdminAgentUseCase(
        model=admin_agent_model,
        store=admin_store,
        gateway_factory=admin_gateway,
        metrics=agent_metrics,
        max_iterations=8,
    )

    admin_agent_use_case = ObservedAdminAgent(
        TracedAdminAgent(admin_agent_use_case, admin_tracer), agent_observer
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with mcp_http.lifespan(app):
            if cache:
                await cache.start()
            loop_observer = asyncio.create_task(observe_event_loop())
            try:
                yield
            finally:
                loop_observer.cancel()
                with suppress(asyncio.CancelledError):
                    await loop_observer
                await admin_agent_model.close()
                for _, chat_model in chat_models:
                    await chat_model.close()
                if cache:
                    await cache.close()
                # Flush buffered Langfuse traces before the worker exits.
                await asyncio.to_thread(agent_observer.shutdown)
                await engine.dispose()
                trace_provider.shutdown()

    app = FastAPI(title="Portfolio", version="0.1.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"])
    import os
    from fastapi.responses import Response
    from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, CollectorRegistry, generate_latest, multiprocess
    from starlette.concurrency import run_in_threadpool
    from app.adapters.outbound.metrics.cache_metrics import redis_metrics

    @app.get("/metrics", include_in_schema=False)
    async def metrics():
        if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
            registry = CollectorRegistry()
            multiprocess.MultiProcessCollector(registry)
            registry.register(BackendProcessCollector())
        else:
            registry = REGISTRY
        redis_snapshot = await redis_metrics(cache)
        payload = await run_in_threadpool(generate_latest, registry)
        return Response(payload + redis_snapshot, media_type=CONTENT_TYPE_LATEST)

    Instrumentator().instrument(app)

    @app.middleware("http")
    async def local_origins(request: Request, call_next):
        origin = request.headers.get("origin")
        allowed_origins = {
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1",
            "http://localhost",
            "http://0.0.0.0",
            "http://0.0.0.0:80",
            "http://127.0.0.1:80",
            "http://localhost:80",
        }
        if (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and origin
            and origin not in allowed_origins
        ):
            valid_request_origins = {
                f"{request.url.scheme}://{request.url.netloc}",
                f"https://{request.url.netloc}",
                f"http://{request.url.netloc}",
            }
            if origin not in valid_request_origins:
                return JSONResponse(
                    {"detail": {"code": "origin_rejected", "message": "Origin not allowed."}},
                    status_code=403,
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    import logging
    import sys

    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    logging.getLogger("admin.agent").setLevel(logging.INFO)
    logger = logging.getLogger("portfolio")

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        logger.error("Database request failed: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "detail": {
                    "code": "database_unavailable",
                    "message": "The portfolio database is unavailable. Check PostgreSQL and run the setup steps.",
                }
            },
        )

    @app.get("/api/health")
    async def health():
        async with engine.connect() as connection:
            count = await connection.scalar(text("SELECT count(*) FROM projects"))
        configured = ai_configured
        return {
            "status": "ok",
            "database": "connected",
            "project_count": count,
            "chat": "configured" if configured else "missing_api_key",
            "model": chat_model_names[0] if chat_model_names else "none",
            "mcp_transport": "in-process",
            "media_storage": media_storage.storage_mode,
        }

    from app.adapters.inbound.http.analytics_routes import router as analytics_router

    app.state.sessions = sessions
    app.state.query_cache = cache
    from app.application.use_cases.public_queries import PublicQueries
    public_queries = PublicQueries(get_project, list_projects, cache or UncachedQueries(), media_storage.resolve_project_dict)
    app.state.public_queries = public_queries
    from app.adapters.inbound.http.content_events import create_content_events_router
    app.include_router(create_content_events_router(cache))
    app.state.admin_session_store = PostgresAdminSessions(sessions)
    app.state.allow_dev_admin_login = settings.allow_dev_admin_login
    app.state.local_admin_proxy_token = settings.local_admin_proxy_token.get_secret_value()
    app.state.admin_store = admin_store
    app.state.admin_agent = admin_agent_use_case
    app.state.admin_dispatcher = dispatcher
    app.state.google_client_id = settings.google_client_id
    app.state.media_storage = media_storage
    app.state.grafana_public_url = settings.grafana_public_url
    app.state.langfuse_url = settings.langfuse_project_url or settings.langfuse_base_url
    from app.adapters.inbound.http.diagram_routes import create_diagram_router
    from app.config import BACKEND_ROOT

    app.include_router(create_diagram_router(BACKEND_ROOT / "data/diagrams"))
    app.include_router(analytics_router)
    from app.adapters.inbound.http.visitor_chat_routes import router as visitor_chat_router
    from app.adapters.outbound.persistence.visitor_chat import chats_today
    app.include_router(visitor_chat_router)
    app.include_router(
        create_router(
            get_project,
            list_projects,
            save_project,
            answer,
            ReorderProjects(repository),
            public_queries=public_queries,
            media_storage=media_storage,
            grafana_public_url=settings.grafana_public_url,
            chats_today=lambda: chats_today(app.state.sessions),
            chat_daily_limit=settings.chat_daily_limit,
        )
    )
    from app.adapters.outbound.parsers.unified_document_parser import UnifiedDocumentParser

    app.include_router(
        create_admin_agent_router(
            admin_agent_use_case,
            document_parser=UnifiedDocumentParser(),
            store=admin_store,
            dispatcher=dispatcher,
        )
    )
    from app.adapters.inbound.http.admin_resources import create_admin_resources_router

    app.include_router(create_admin_resources_router(admin_store, settings, media_storage))
    app.mount("/mcp", mcp_http)

    app.add_middleware(RequestTimingMiddleware)
    return app
