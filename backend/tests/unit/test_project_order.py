from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.inbound.http.routes import create_router
from app.application.use_cases.projects import (
    GetProject,
    ListProjects,
    ReorderProjects,
    SaveProject,
)
from app.domain.project import InvalidProjectOrder
from tests.admin_helpers import MemorySessions


async def test_reorder_rejects_duplicate_or_unknown_category_before_repository():
    repository = AsyncMock()
    use_case = ReorderProjects(repository)
    for category, ids in [
        ("Academic project", ["a", "a"]),
        ("Work", ["a"]),
        ("Open Source contribution", ["a"]),
    ]:
        with pytest.raises(InvalidProjectOrder):
            await use_case.execute(category, ids)
    repository.reorder.assert_not_awaited()


async def test_reorder_passes_complete_order_to_repository(project):
    repository = AsyncMock()
    repository.reorder.return_value = [replace(project, display_order=0)]
    assert await ReorderProjects(repository).execute("Academic project", [project.id]) == [project]
    repository.reorder.assert_awaited_once_with("Academic project", [project.id])


async def test_reorder_accepts_personal_project(project):
    repository = AsyncMock()
    repository.reorder.return_value = [project]
    assert await ReorderProjects(repository).execute("Personal project", [project.id]) == [project]
    repository.reorder.assert_awaited_once_with("Personal project", [project.id])


async def test_order_route_requires_real_admin_session(repository, monkeypatch):
    import time

    from app.adapters.inbound.http import admin_session

    app = FastAPI()
    app.state.admin_session_store = MemorySessions()
    app.state.admin_session_store.entries = {
        "test-session": ("admin@example.test", time.time() + 60)
    }
    role = AsyncMock(return_value=True)
    monkeypatch.setattr(admin_session, "is_admin", role)
    reorder = AsyncMock()
    reorder.execute.return_value = [repository.project]
    app.include_router(
        create_router(
            GetProject(repository),
            ListProjects(repository),
            SaveProject(repository),
            AsyncMock(),
            reorder,
        )
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        body = {"project_type": "Academic project", "project_ids": [repository.project.id]}
        assert (await client.post("/api/projects/order", json=body)).status_code == 401
        reorder.execute.assert_not_awaited()
        client.cookies.set(admin_session.COOKIE_NAME, "test-session")
        assert (await client.post("/api/projects/order", json=body)).status_code == 200
        reorder.execute.assert_awaited_once_with(body["project_type"], body["project_ids"])
        reorder.execute.side_effect = InvalidProjectOrder("Reload the list")
        assert (await client.post("/api/projects/order", json=body)).status_code == 409
        reorder.execute.side_effect = None
        personal = {"project_type": "Personal project", "project_ids": [repository.project.id]}
        assert (await client.post("/api/projects/order", json=personal)).status_code == 200
        reorder.execute.assert_awaited_with("Personal project", personal["project_ids"])
        invalid = {"project_type": "Open Source contribution", "project_ids": [repository.project.id]}
        assert (await client.post("/api/projects/order", json=invalid)).status_code == 422
        role.return_value = False
        assert (await client.post("/api/projects/order", json=body)).status_code == 403
