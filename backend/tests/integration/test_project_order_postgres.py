"""Run against the local DB inside an outer transaction which is always rolled back."""

import os
import uuid
from dataclasses import replace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.outbound.persistence.repository import PostgresProjectRepository
from app.config import Settings
from app.domain.project import InvalidProjectOrder

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        os.getenv("RUN_ORDER_DB_TESTS") != "1",
        reason="Opt in to rollback-only local database checks",
    ),
]


async def test_order_is_atomic_and_content_edits_preserve_it():
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                repo = PostgresProjectRepository(
                    async_sessionmaker(
                        conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
                    )
                )
                originals = [
                    p
                    for p in await repo.list(status=None, include_archived=True)
                    if p.project_type == "Professional project"
                ]
                assert originals
                ids = [p.id for p in reversed(originals)]
                ordered = await repo.reorder("Professional project", ids)
                assert [p.id for p in ordered] == ids
                assert [p.display_order for p in ordered] == list(range(len(ids)))
                assert [p.body_html for p in ordered] == [p.body_html for p in reversed(originals)]
                for invalid in [ids[:-1], ids + [ids[0]], ids + ["missing"]]:
                    with pytest.raises(InvalidProjectOrder):
                        await repo.reorder("Professional project", invalid)
                    assert [
                        p.id
                        for p in await repo.list(status=None, include_archived=True)
                        if p.project_type == "Professional project"
                    ] == ids
                stale = originals[0]
                with pytest.raises(InvalidProjectOrder):
                    await repo.save(replace(stale, archive=not stale.archive))
                stale = await repo.get(stale.id)
                await repo.save(replace(stale, archive=not stale.archive, display_order=999))
                saved = await repo.get(stale.id)
                assert saved.display_order == ids.index(stale.id)
                assert saved.archive != stale.archive
                new = replace(
                    stale, id="ordering-test-" + uuid.uuid4().hex, display_order=0, revision=0
                )
                await repo.save(new)
                assert (await repo.get(new.id)).display_order == len(ids)
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


async def test_personal_project_can_be_saved_and_reordered():
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                repo = PostgresProjectRepository(
                    async_sessionmaker(
                        conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
                    )
                )
                before = await repo.list(status=None, include_archived=True)
                moved = before[:2]
                assert len(moved) == 2
                for project in moved:
                    await repo.save(replace(project, project_type="Personal project"))
                after = await repo.list(status=None, include_archived=True)
                assert {p.id for p in after} == {p.id for p in before}
                personal = [p for p in after if p.project_type == "Personal project"]
                assert [p.id for p in personal] == [p.id for p in moved]
                ids = [p.id for p in reversed(personal)]
                ordered = await repo.reorder("Personal project", ids)
                assert [p.id for p in ordered] == ids
                assert [p.display_order for p in ordered] == [0, 1]
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
