import os
from collections import defaultdict

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.outbound.metrics.request_timing import (
    CURRENT,
    ObservedAsyncSession,
    ObservedPool,
    instrument_engine,
)

URL = os.getenv("PORTFOLIO_TEST_DATABASE_URL", "")
pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not URL, reason="Requires disposable PostgreSQL database"),
]


@pytest.mark.asyncio
async def test_transaction_label_pool_sql_lock_and_commit():
    assert URL.rsplit("/", 1)[-1].endswith("_test")
    engine = create_async_engine(URL, poolclass=ObservedPool, pool_pre_ping=True)
    instrument_engine(engine)
    context = {"request_id": "b" * 32, "stages": defaultdict(list)}
    token = CURRENT.set(context)
    sessions = async_sessionmaker(engine, class_=ObservedAsyncSession)
    try:
        async with sessions.begin() as session:
            label = await session.scalar(text("SHOW application_name"))
            assert label == "portfolio:" + "b" * 32
            await session.execute(text("SELECT pg_advisory_xact_lock(18102026)"))
            await session.execute(text("SELECT pg_sleep(0.02)"))
        stages = context["stages"]
        assert stages["db_pool_acquire"]
        assert max(stages["db_sql"]) >= .02
        assert stages["db_advisory_lock"]
        assert stages["db_flush_commit"]
        assert stages["db_transaction"]
    finally:
        CURRENT.reset(token)
    # The label must not leak to the next request borrowing the same connection.
    async with engine.connect() as connection:
        assert await connection.scalar(text("SHOW application_name")) != label
    await engine.dispose()
