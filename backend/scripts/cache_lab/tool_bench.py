"""Measure the real in-process MCP transport used by the visitor chatbot."""

import asyncio
import inspect
import json
import statistics
import time

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.inbound.mcp.server import create_mcp_server
from app.adapters.outbound.mcp.client import MCPToolGateway
from app.adapters.outbound.persistence.repository import (
    PostgresProfileRepository,
    PostgresProjectRepository,
)
from app.application.use_cases.profile import GetProfile
from app.application.use_cases.projects import GetProject, ListProjects
from app.config import Settings


async def main():
    settings = Settings()
    engine = create_async_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)
    sessions = async_sessionmaker(engine)
    repo = PostgresProjectRepository(sessions)
    options = {}
    cache = None
    if "cache" in inspect.signature(create_mcp_server).parameters:
        from app.adapters.outbound.cache.redis_queries import RedisQueries

        cache = RedisQueries(settings.redis_url.get_secret_value(), engine)
        await cache.invalidate()
        options = {"cache": cache}
    server = create_mcp_server(
        GetProject(repo),
        ListProjects(repo),
        GetProfile(PostgresProfileRepository(sessions)),
        **options,
    )
    gateway = MCPToolGateway(server)
    results = {}
    for name, args in [
        ("get_project", {"project_id": "lab-project-00"}),
        ("get_engineering_background", {}),
        ("get_skill_evidence", {"skill": "Python"}),
    ]:
        samples = []
        for _ in range(31):
            started = time.perf_counter()
            result = await gateway.call(name, args)
            samples.append((time.perf_counter() - started) * 1000)
            assert result
        results[name] = {
            "cold_ms": samples[0],
            "warm_median_ms": statistics.median(samples[1:]),
            "warm_p95_ms": sorted(samples[1:])[28],
            "samples": 30,
        }
    if cache:
        for name, args in [
            ("get_project", {"project_id": "lab-project-00"}),
            ("get_engineering_background", {}),
            ("get_skill_evidence", {"skill": "Python"}),
        ]:
            misses = []
            for _ in range(20):
                await cache.invalidate()
                started = time.perf_counter()
                await gateway.call(name, args)
                misses.append((time.perf_counter() - started) * 1000)
            results[name]["miss_median_ms"] = statistics.median(misses)
            results[name]["miss_samples"] = len(misses)
    print(json.dumps(results))
    if cache:
        await cache.close()
    await engine.dispose()


asyncio.run(main())
