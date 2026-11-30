"""Real disposable PostgreSQL; fixture answers and country lookup, no external calls."""

import os
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.inbound.http import visitor_chat_routes
from app.adapters.inbound.http.analytics_routes import router as analytics_router
from app.adapters.inbound.http.routes import create_router
from app.adapters.outbound.persistence.models import PageView, User, VisitorChatEvent
from app.application.use_cases.answer_project_question import ChatFailure, ChatResult
from app.application.use_cases.projects import GetProject, ListProjects, SaveProject
from tests.admin_helpers import authorize_test_app

URL = os.getenv("PORTFOLIO_TEST_DATABASE_URL", "")
pytestmark = [pytest.mark.postgres, pytest.mark.skipif(not URL, reason="Disposable PostgreSQL required")]


@pytest.fixture
async def history_system(repository, monkeypatch):
    assert URL.split("?")[0].endswith("_test")
    engine = create_async_engine(URL)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as session, session.begin():
        await session.execute(text("TRUNCATE visitor_chat_events, analytics_excluded_ips, page_views, users RESTART IDENTITY"))
        session.add(User(username="Admin", email="admin@example.test", role="admin"))
    app = FastAPI()
    authorize_test_app(app)
    app.state.sessions = sessions
    answer = AsyncMock()
    answer.execute.return_value = ChatResult("fixture", "A grounded answer.", [], [], "answered")
    app.include_router(create_router(GetProject(repository), ListProjects(repository), SaveProject(repository), answer))
    app.include_router(visitor_chat_routes.router)
    app.include_router(analytics_router)
    country = AsyncMock(return_value="Germany")
    monkeypatch.setattr(visitor_chat_routes, "get_country_from_ip", country)
    async with AsyncClient(transport=ASGITransport(app), base_url="https://portfolio.test") as client:
        yield client, sessions, answer, country
    await engine.dispose()


def admin(client):
    client.cookies.set("portfolio_admin_session", "fixture-session")


async def ask(client, source="typed", ip="8.8.8.8", **extra):
    return await client.post("/api/chat", json={"question": "What did Binh build?", "source": source},
                             headers={"x-forwarded-for": f"{ip}, 10.0.1.5", **extra})


async def test_sources_private_history_pagination_and_manual_delete(history_system):
    client, sessions, answer, country = history_system
    for source in ("typed", "suggested"):
        assert (await ask(client, source)).status_code == 200
    assert (await client.get("/api/admin/visitor-chat")).status_code == 401
    assert (await client.post("/api/admin/visitor-chat/exclude-current-ip")).status_code == 401
    admin(client)
    response = await client.get("/api/admin/visitor-chat?page_size=1")
    assert response.headers["cache-control"] == "no-store"
    latest = response.json()
    assert latest["total"] == 2 and len(latest["items"]) == 1
    row = latest["items"][0]
    assert (row["source"], row["answer"], row["country"], row["ip_address"]) == ("suggested", "A grounded answer.", "Germany", "8.8.8.8")
    assert (await client.get("/api/admin/visitor-chat?page=2&page_size=1")).json()["items"][0]["source"] == "typed"
    client.cookies.clear()
    assert (await client.delete(f'/api/admin/visitor-chat/{row["id"]}')).status_code == 401
    admin(client)
    assert (await client.delete(f'/api/admin/visitor-chat/{row["id"]}')).status_code == 204
    assert (await client.get("/api/admin/visitor-chat")).json()["total"] == 1
    async with sessions() as session:
        assert await session.get(VisitorChatEvent, row["id"]) is None


async def test_owner_exclusion_also_filters_existing_country_counts(history_system):
    client, sessions, *_ = history_system
    await ask(client, ip="8.8.8.8")
    async with sessions() as session, session.begin():
        for ip, country in [("8.8.8.8", "Germany"), ("1.1.1.1", "Germany"), ("1.1.1.1", "Germany"),
                            ("9.9.9.9", "Italy"), ("local", "Local"), ("8.8.4.4", "Unknown"), ("8.8.4.5", None)]:
            session.add(PageView(path="/projects/example", ip_address=ip, country=country))
    admin(client)
    headers = {"x-forwarded-for": "8.8.8.8, 10.0.1.5"}
    for _ in range(2):
        assert (await client.post("/api/admin/visitor-chat/exclude-current-ip", headers=headers)).json()["excluded"]
    stats = (await client.get("/api/analytics/stats?path=/projects/example")).json()
    assert stats["total_views"] == 7
    assert sorted(stats["countries"], key=lambda row: row["country"]) == [{"country": "Germany", "views": 1}, {"country": "Italy", "views": 1}]
    assert (await client.get("/api/admin/visitor-chat")).json()["total"] == 0
    client.cookies.clear()
    await ask(client, ip="8.8.8.8")
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(VisitorChatEvent)) == 1  # Original only.


async def test_requests_without_a_public_address_are_not_recorded(history_system):
    client, sessions, _, country = history_system
    await ask(client, **{"x-forwarded-for": "127.0.0.1, 10.0.0.5"})
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(VisitorChatEvent)) == 0
    country.assert_not_awaited()


async def test_a_claimed_local_origin_is_still_recorded_and_counted(history_system):
    # The daily chat limit counts this history, so a header the client controls must not skip it.
    client, sessions, _, _ = history_system
    await ask(client, origin="http://localhost:5173")
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(VisitorChatEvent)) == 1


async def test_admin_chat_and_invalid_source_are_not_recorded(history_system):
    client, sessions, answer, _ = history_system
    admin(client)
    assert (await ask(client)).status_code == 200
    client.cookies.clear()
    assert (await ask(client, "untrusted")).status_code == 422
    assert answer.execute.await_count == 1
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(VisitorChatEvent)) == 0


async def test_error_and_unsupported_results_keep_the_visible_reply(history_system):
    client, _, answer, _ = history_system
    answer.execute.return_value = ChatResult("fixture", "Outside my scope.", [], [], "unsupported")
    await ask(client)
    answer.execute.side_effect = ChatFailure("provider_unavailable", "Please try again later.", "fixture", [])
    response = await ask(client)
    assert response.status_code == 503 and response.json()["detail"]["code"] == "provider_unavailable"
    admin(client)
    rows = (await client.get("/api/admin/visitor-chat")).json()["items"]
    assert [(r["status"], r["answer"]) for r in rows] == [("error", "Please try again later."), ("unsupported", "Outside my scope.")]


async def test_history_failure_does_not_break_chat_or_leak_content(history_system, monkeypatch, caplog):
    client, _, _, country = history_system
    country.side_effect = RuntimeError("sensitive-error")
    assert (await ask(client)).status_code == 200
    assert "could not be saved" in caplog.text
    assert "sensitive-error" not in caplog.text and "What did Binh" not in caplog.text
