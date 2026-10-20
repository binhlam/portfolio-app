"""Redis/PostgreSQL regression checks with explicit disposable test services."""

import asyncio
import os
from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.outbound.cache.redis_queries import RedisQueries

DATABASE_URL = os.getenv("PORTFOLIO_TEST_DATABASE_URL", "")
REDIS_URL = os.getenv("PORTFOLIO_TEST_REDIS_URL", "")
pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        not DATABASE_URL or not REDIS_URL,
        reason="Requires explicit disposable PostgreSQL and Redis test services",
    ),
]


@pytest.fixture
async def cache(project):
    from app.adapters.outbound.persistence.repository import PostgresProjectRepository

    assert (make_url(DATABASE_URL).database or "").endswith("_test"), "Refuse a non-test database"
    engine = create_async_engine(DATABASE_URL)
    c = RedisQueries(REDIS_URL, engine, prefix="test:" + uuid4().hex)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE projects, about_profile, cache_invalidations"))
        repository = PostgresProjectRepository(async_sessionmaker(engine, expire_on_commit=False))
        for id, changes in [
            ("cache-test-public", {}),
            ("cache-test-draft", {"status": "draft"}),
            ("cache-test-archived", {"archive": True}),
        ]:
            await repository.save(replace(project, id=id, **changes))
        await c.synchronize()
        yield c
    finally:
        await c.close()
        await engine.dispose()


async def test_hit_avoids_loader_and_failed_fills_not_cached(cache):
    calls = 0

    async def load():
        nonlocal calls
        calls += 1
        return '{"value":1}'

    assert await cache.read("x", load) == await cache.read("x", load)
    assert calls == 1 and cache.hits == 1
    await cache.invalidate()
    await cache.read("x", load)
    assert calls == 2

    async def fail():
        raise ValueError("private/not found")

    with pytest.raises(ValueError):
        await cache.read("private", fail)
    assert await cache.read("private", load) == '{"value":1}'


async def test_old_inflight_fill_cannot_poison_after_invalidation(cache):
    entered, release = asyncio.Event(), asyncio.Event()

    async def old():
        entered.set()
        await release.wait()
        return "old"

    task = asyncio.create_task(cache.read("article", old))
    await entered.wait()
    await cache.invalidate()
    release.set()
    assert await task == "old"  # Already-running reader is allowed its snapshot.

    async def fresh():
        return "new"

    assert await cache.read("article", fresh) == "new"


async def test_same_worker_cold_requests_coalesce(cache):
    calls = 0

    async def load():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.02)
        return "value"

    assert await asyncio.gather(*(cache.read("same", load) for _ in range(12))) == ["value"] * 12
    assert calls == 1


async def test_rollback_does_not_enqueue_but_commit_does(cache):
    await cache.synchronize()
    async with cache.engine.connect() as connection:
        tx = await connection.begin()
        await connection.execute(
            text("UPDATE projects SET revision=revision+1 WHERE id='cache-test-public'")
        )
        assert await connection.scalar(text("SELECT count(*) FROM cache_invalidations")) >= 1
        await tx.rollback()
        assert await connection.scalar(text("SELECT count(*) FROM cache_invalidations")) == 0
    async with cache.engine.begin() as connection:
        await connection.execute(
            text("UPDATE projects SET revision=revision+1 WHERE id='cache-test-public'")
        )
    await cache.synchronize()
    async with cache.engine.connect() as connection:
        assert await connection.scalar(text("SELECT count(*) FROM cache_invalidations")) == 0


async def test_redis_unavailable_falls_back_without_losing_committed_invalidation(cache):
    from redis.exceptions import ConnectionError

    original = cache.redis.eval

    async def broken(*args, **kwargs):
        raise ConnectionError("injected outage")

    cache.redis.eval = broken

    async def load():
        return "database"

    assert await cache.read("x", load) == "database"
    async with cache.engine.begin() as connection:
        await connection.execute(
            text("UPDATE projects SET revision=revision+1 WHERE id='cache-test-public'")
        )
    await cache.synchronize()
    async with cache.engine.connect() as connection:
        assert await connection.scalar(text("SELECT count(*) FROM cache_invalidations")) > 0
    cache.redis.eval = original
    await cache.synchronize()
    async with cache.engine.connect() as connection:
        assert await connection.scalar(text("SELECT count(*) FROM cache_invalidations")) == 0


async def test_public_http_and_mcp_warm_hits_execute_no_sql(cache):
    from fastmcp import Client
    from sqlalchemy import event
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.adapters.inbound.mcp.server import create_mcp_server
    from app.adapters.outbound.persistence.repository import (
        PostgresProfileRepository,
        PostgresProjectRepository,
    )
    from app.application.use_cases.profile import GetProfile
    from app.application.use_cases.projects import GetProject, ListProjects
    from app.application.use_cases.public_queries import PublicQueries

    sessions = async_sessionmaker(cache.engine)
    repository = PostgresProjectRepository(sessions)
    get_project, list_projects = GetProject(repository), ListProjects(repository)
    profile = GetProfile(PostgresProfileRepository(sessions))
    queries = PublicQueries(get_project, list_projects, cache, lambda value: value)
    server = create_mcp_server(get_project, list_projects, profile, cache=cache)
    statements = []

    def sql(*args):
        statements.append(args[2])

    event.listen(cache.engine.sync_engine, "before_cursor_execute", sql)
    try:
        first = await queries.project("cache-test-public")
        assert statements
        statements.clear()
        assert await queries.project("cache-test-public") == first
        assert statements == []
        async with Client(server) as client:
            result = await client.call_tool("get_skill_evidence", {"skill": "Python"})
            assert not result.is_error and statements
            statements.clear()
            cached = await client.call_tool("get_skill_evidence", {"skill": "Python", "limit": 5})
            assert cached.data == result.data
            assert statements == []  # Omitted and explicit defaults share a key.
            for hidden in ["cache-test-draft", "cache-test-archived"]:
                with pytest.raises(Exception, match="No public project"):
                    await client.call_tool("get_project", {"project_id": hidden})
    finally:
        event.remove(cache.engine.sync_engine, "before_cursor_execute", sql)


async def test_content_session_invalidates_immediately_after_commit(cache):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.adapters.outbound.persistence.cache_session import ContentSession
    from app.adapters.outbound.persistence.models import ProjectRecord

    sessions = async_sessionmaker(
        cache.engine, class_=ContentSession, expire_on_commit=False, info={"query_cache": cache}
    )

    async def title():
        async with sessions() as session:
            return (await session.get(ProjectRecord, "cache-test-public")).title

    original = await cache.read("title", title)
    try:
        async with sessions() as session, session.begin():
            row = await session.get(ProjectRecord, "cache-test-public")
            row.title = original + " updated"
        assert await cache.read("title", title) == original + " updated"
    finally:
        async with sessions() as session, session.begin():
            row = await session.get(ProjectRecord, "cache-test-public")
            row.title = original
