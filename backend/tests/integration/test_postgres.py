import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.outbound.persistence.repository import PostgresProjectRepository
from app.config import Settings

pytestmark = [pytest.mark.postgres, pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1", reason="Set RUN_POSTGRES_TESTS=1 for local read-only DB tests",
)]


async def test_repository_reads_migrated_database(project):
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        repository = PostgresProjectRepository(async_sessionmaker(engine))
        record = await repository.get(project.id)
        assert record == project
        assert await repository.get("missing") is None
        assert project.id in [row.id for row in await repository.list()]
        async with engine.connect() as connection:
            assert await connection.scalar(text("SELECT version_num FROM alembic_version")) == "0001"
    finally:
        await engine.dispose()


async def test_runtime_role_is_non_superuser_and_read_only():
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        async with engine.connect() as connection:
            row = (await connection.execute(text(
                "SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user"
            ))).one()
            assert tuple(row) == (False, False, False)
            for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                assert not await connection.scalar(text(
                    "SELECT has_table_privilege(current_user, 'projects', :privilege)"
                ), {"privilege": privilege})
            assert await connection.scalar(text("SELECT has_table_privilege(current_user, 'projects', 'SELECT')"))
    finally:
        await engine.dispose()

