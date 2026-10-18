from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.adapters.inbound.http.routes import create_router
from app.adapters.inbound.mcp.server import create_mcp_server
from app.adapters.outbound.ai.gemini import GeminiLanguageModel
from app.adapters.outbound.mcp.client import MCPToolGateway
from app.adapters.outbound.persistence.repository import (
    PostgresProfileRepository,
    PostgresProjectRepository,
)
from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.application.use_cases.answer_project_question import AnswerProjectQuestion
from app.application.use_cases.profile import GetProfile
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
        settings.database_url.get_secret_value(), pool_pre_ping=True,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000"},
    )
    repository = PostgresProjectRepository(async_sessionmaker(engine, expire_on_commit=False))
    profile_repository = PostgresProfileRepository(async_sessionmaker(engine, expire_on_commit=False))
    get_profile = GetProfile(profile_repository)
    get_project = GetProject(repository)
    list_projects = ListProjects(repository)
    save_project = SaveProject(repository)
    mcp = create_mcp_server(get_project, list_projects, get_profile)
    mcp_http = mcp.http_app(path="/")
    models_list = [m.strip() for m in settings.gemini_models.split(",") if m.strip()]
    model = GeminiLanguageModel(
        settings.gemini_api_key.get_secret_value(), models_list,
        settings.model_timeout_seconds,
    )
    answer = AnswerProjectQuestion(model, MCPToolGateway(mcp))
    media_storage = MediaStorageAdapter(
        use_s3=settings.is_s3_media_enabled,
        s3_bucket_name=settings.s3_bucket_name,
        aws_region=settings.aws_region,
        s3_endpoint_url=settings.s3_endpoint_url,
        cdn_base_url=settings.cdn_base_url,
    )


    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with mcp_http.lifespan(app):
            try:
                yield
            finally:
                await model.close()
                await engine.dispose()

    app = FastAPI(title="Portfolio", version="0.1.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"])
    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

    @app.middleware("http")
    async def local_origins(request: Request, call_next):
        origin = request.headers.get("origin")
        allowed_origins = {
            "http://127.0.0.1:5173", "http://localhost:5173",
            "http://127.0.0.1:8000", "http://localhost:8000",
            "http://127.0.0.1", "http://localhost",
            "http://0.0.0.0", "http://0.0.0.0:80",
            "http://127.0.0.1:80", "http://localhost:80",
        }
        if request.method == "POST" and origin and origin not in allowed_origins:
            valid_request_origins = {
                f"{request.url.scheme}://{request.url.netloc}",
                f"https://{request.url.netloc}",
                f"http://{request.url.netloc}",
            }
            if origin not in valid_request_origins:
                return JSONResponse({"detail": {"code": "origin_rejected", "message": "Origin not allowed."}}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    import logging
    logger = logging.getLogger("portfolio")
    
    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        logger.error(f"Database error: {exc}", exc_info=True)
        return JSONResponse(status_code=503, content={"detail": {
            "code": "database_unavailable",
            "message": "The portfolio database is unavailable. Check PostgreSQL and run the setup steps.",
        }})

    @app.get("/api/health")
    async def health():
        async with engine.connect() as connection:
            count = await connection.scalar(text("SELECT count(*) FROM projects"))
        configured = bool(settings.gemini_api_key.get_secret_value().strip())
        return {
            "status": "ok", "database": "connected", "project_count": count,
            "chat": "configured" if configured else "missing_api_key",
            "model": models_list[0] if models_list else "none",
            "mcp_transport": "in-process",
            "media_storage": media_storage.storage_mode,
        }

    from app.adapters.inbound.http.analytics_routes import router as analytics_router
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    app.state.admin_sessions = {}
    app.state.google_client_id = settings.google_client_id
    app.state.media_storage = media_storage
    app.state.grafana_public_url = settings.grafana_public_url
    from app.adapters.inbound.http.diagram_routes import create_diagram_router
    from app.config import BACKEND_ROOT
    app.include_router(create_diagram_router(BACKEND_ROOT / "data/diagrams"))
    app.include_router(analytics_router)
    app.include_router(
        create_router(
            get_project,
            list_projects,
            save_project,
            answer,
            ReorderProjects(repository),
            media_storage=media_storage,
            grafana_public_url=settings.grafana_public_url,
        )
    )
    app.mount("/mcp", mcp_http)

    return app
