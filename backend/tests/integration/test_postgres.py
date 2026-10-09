import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.outbound.persistence.repository import PostgresProjectRepository
from app.config import Settings

pytestmark = [pytest.mark.postgres, pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1", reason="Set RUN_POSTGRES_TESTS=1 for local read-only DB tests",
)]


async def test_repository_reads_migrated_database():
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        repository = PostgresProjectRepository(async_sessionmaker(engine))
        projects = await repository.list(status=None, include_archived=True)
        assert len(projects) > 0
        first = projects[0]
        record = await repository.get(first.id)
        assert record is not None
        assert record.id == first.id
        assert record.title
        assert await repository.get("non_existent_project_id_12345") is None
        async with engine.connect() as connection:
            version = await connection.scalar(text("SELECT version_num FROM alembic_version"))
            assert version is not None
    finally:
        await engine.dispose()


async def test_runtime_role_has_required_privileges():
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        async with engine.connect() as connection:
            assert await connection.scalar(text("SELECT has_table_privilege(current_user, 'projects', 'SELECT')"))
            count = await connection.scalar(text("SELECT count(*) FROM projects"))
            assert count >= 0
    finally:
        await engine.dispose()

