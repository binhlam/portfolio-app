from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.inbound.http.routes import create_router
from app.application.use_cases.answer_project_question import ChatFailure
from app.application.use_cases.projects import GetProject, ListProjects, SaveProject
from tests.admin_helpers import authorize_test_app


@pytest.fixture
async def client(repository):
    answer = AsyncMock()
    answer.execute.side_effect = ChatFailure("missing_api_key", "Add the key", "test", [])
    app = FastAPI()
    authorize_test_app(app)
    app.include_router(
        create_router(
            GetProject(repository), ListProjects(repository), SaveProject(repository), answer
        )
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        client.test_app = app
        yield client


async def test_rest_list_and_detail(client, project):
    response = await client.get("/api/projects")
    assert response.status_code == 200
    assert response.json()[0]["id"] == project.id
    response = await client.get(f"/api/projects/{project.id}")
    assert response.status_code == 200
    assert response.json()["title"] == project.title


async def test_unknown_project_returns_404_before_model(client):
    assert (await client.get("/api/projects/missing")).status_code == 404
    response = await client.post("/api/chat", json={"project_id": "missing", "question": "Explain"})
    assert response.status_code == 404


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
async def test_invalid_questions_rejected(client, project, question):
    response = await client.post("/api/chat", json={"project_id": project.id, "question": question})
    assert response.status_code == 422


@pytest.mark.parametrize("session_id", ["short", "has space here", "x" * 65, "<script>alert(1)</script>"])
async def test_invalid_chat_session_ids_are_rejected(client, project, session_id):
    response = await client.post(
        "/api/chat", json={"project_id": project.id, "question": "Explain", "session_id": session_id}
    )
    assert response.status_code == 422


async def test_chat_session_is_visible_during_the_answer_and_reset_after(repository, project):
    from dataclasses import dataclass, field

    from app.adapters.request_context import chat_session

    seen = []

    @dataclass
    class Result:
        request_id: str = "r"
        answer: str = "ok"
        sources: list = field(default_factory=list)
        trace: list = field(default_factory=list)
        status: str = "answered"

    class Answer:
        async def execute(self, question, project_id=None):
            seen.append(chat_session.get())
            return Result()

    app = FastAPI()
    app.include_router(create_router(GetProject(repository), ListProjects(repository), SaveProject(repository), Answer()))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        ok = await client.post("/api/chat", json={"question": "Explain", "session_id": "3f6c2a9e-tab-session"})
        assert ok.status_code == 200
        assert (await client.post("/api/chat", json={"question": "Explain"})).status_code == 200
    assert seen == ["3f6c2a9e-tab-session", None]
    assert chat_session.get() is None


async def test_missing_key_has_structured_failure(client, project):
    response = await client.post(
        "/api/chat", json={"project_id": project.id, "question": "Explain"}
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "missing_api_key"


async def test_archive_hides_list_without_deleting_content_and_can_be_restored(client, project):
    authorize_test_app(client.test_app, client)
    payload = project.to_dict()
    payload["archive"] = True
    saved = await client.put(f"/api/projects/{project.id}", json=payload)
    assert saved.status_code == 200
    assert saved.json()["archive"] is True
    assert (await client.get("/api/projects")).json() == []
    retained = (await client.get(f"/api/projects/{project.id}")).json()
    assert retained["title"] == project.title
    assert retained["contributions"] == list(project.contributions)
    assert retained["status"] == "published"
    saved_cookies = dict(client.cookies)
    client.cookies.clear()
    assert (await client.get(f"/api/projects/{project.id}")).status_code == 200
    assert (await client.get("/api/projects?include_archived=true")).status_code == 401
    client.cookies.update(saved_cookies)
    payload["archive"] = False
    assert (await client.put(f"/api/projects/{project.id}", json=payload)).status_code == 200
    assert (await client.get("/api/projects")).json()[0]["id"] == project.id


async def test_legacy_save_defaults_archive_to_false(client, project):
    authorize_test_app(client.test_app, client)
    payload = project.to_dict()
    payload.pop("archive")
    response = await client.put(f"/api/projects/{project.id}", json=payload)
    assert response.status_code == 200
    assert response.json()["archive"] is False


async def test_save_accepts_personal_project_and_rejects_unknown_type(client, project):
    authorize_test_app(client.test_app, client)
    payload = project.to_dict()
    payload["project_type"] = "Personal project"
    response = await client.put(f"/api/projects/{project.id}", json=payload)
    assert response.status_code == 200
    assert response.json()["project_type"] == "Personal project"
    assert (await client.get("/api/projects")).json()[0]["project_type"] == "Personal project"
    for invalid in ["Open Source contribution", "Research", ""]:
        payload = {**response.json(), "project_type": invalid}
        assert (await client.put(f"/api/projects/{project.id}", json=payload)).status_code == 422


async def test_admin_monitoring_and_s3_media_switch(repository, project):
    from app.adapters.outbound.storage.media_storage import MediaStorageAdapter

    answer = AsyncMock()
    s3_storage = MediaStorageAdapter(
        use_s3=True,
        s3_bucket_name="portfolio-media-prod",
        cdn_base_url="https://cdn.portfolio.dev",
    )
    app = FastAPI()
    app.include_router(
        create_router(
            GetProject(repository),
            ListProjects(repository),
            SaveProject(repository),
            answer,
            media_storage=s3_storage,
            grafana_public_url="https://grafana.portfolio.dev",
        )
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as s3_client:
        authorize_test_app(app, s3_client)
        mon = await s3_client.get("/api/admin/monitoring")
        assert mon.status_code == 200
        assert mon.json() == {
            "grafana_url": "https://grafana.portfolio.dev",
            "media_storage_mode": "s3",
        }
        app.state.langfuse_url = "https://cloud.langfuse.com/project/portfolio"
        observability = await s3_client.get("/api/admin/observability")
        assert observability.status_code == 200
        assert observability.json() == {"langfuse_url": "https://cloud.langfuse.com/project/portfolio"}
        payload = project.to_dict()
        payload["thumbnail"] = "/images/sample-cover.png"
        payload["body_html"] = '<p><img src="/images/inline.png"/></p>'
        await s3_client.put(f"/api/projects/{project.id}", json=payload)

        fetched = (await s3_client.get(f"/api/projects/{project.id}")).json()
        assert fetched["thumbnail"] == "https://cdn.portfolio.dev/images/sample-cover.png"
        assert 'src="https://cdn.portfolio.dev/images/inline.png"' in fetched["body_html"]


@pytest.mark.parametrize('code,status', [('timeout',504),('provider_unavailable',503),('provider_timeout',503),('invalid_request',502)])
async def test_resilient_chat_http_failure_and_slot_release(repository, code, status):
    answer = AsyncMock()
    answer.execute.side_effect = ChatFailure(code, 'Safe failure', 'request-1', [])
    app = FastAPI()
    app.include_router(create_router(GetProject(repository), ListProjects(repository), SaveProject(repository), answer))
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
        for _ in range(3):
            response = await client.post('/api/chat', json={'question':'Explain'})
            assert response.status_code == status  # A failure must release the concurrency slot.
            assert response.json()['detail']['request_id'] == 'request-1'


async def test_public_reads_hide_author_notes_but_admin_editor_keeps_them(client, project):
    assert project.evidence and project.limitations
    listed = (await client.get("/api/projects")).json()[0]
    detail = (await client.get(f"/api/projects/{project.id}")).json()
    for view in (listed, detail):
        assert "evidence" not in view and "limitations" not in view
        assert view["title"] == project.title

    authorize_test_app(client.test_app, client)
    detail = (await client.get(f"/api/projects/{project.id}")).json()
    assert detail["limitations"] == list(project.limitations)
    assert len(detail["evidence"]) == len(project.evidence)
    # Saving what the editor loaded must keep the notes in the record.
    assert (await client.put(f"/api/projects/{project.id}", json=detail)).status_code == 200
    assert (await client.get("/api/projects")).json()[0]["limitations"] == list(project.limitations)


async def test_chat_daily_limit_stops_visitors_but_not_the_signed_in_admin(repository):
    answer = AsyncMock()
    answer.execute.side_effect = ChatFailure("provider_unavailable", "Safe failure", "request-1", [])
    used = {"count": 2}

    async def chats_today():
        return used["count"]

    app = FastAPI()
    app.include_router(create_router(GetProject(repository), ListProjects(repository), SaveProject(repository),
                                     answer, chats_today=chats_today, chat_daily_limit=3))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/chat", json={"question": "Explain"})).status_code == 503  # under the limit
        used["count"] = 3
        blocked = await client.post("/api/chat", json={"question": "Explain"})
        assert blocked.status_code == 429 and blocked.json()["detail"]["code"] == "daily_limit"
        assert answer.execute.await_count == 1   # the model is not called once the budget is spent

        authorize_test_app(app, client)
        assert (await client.post("/api/chat", json={"question": "Explain"})).status_code == 503


async def test_a_failing_limit_check_does_not_block_the_chat(repository):
    answer = AsyncMock()
    answer.execute.side_effect = ChatFailure("provider_unavailable", "Safe failure", "request-1", [])

    async def broken():
        raise RuntimeError("database down")

    app = FastAPI()
    app.include_router(create_router(GetProject(repository), ListProjects(repository), SaveProject(repository),
                                     answer, chats_today=broken, chat_daily_limit=1))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/chat", json={"question": "Explain"})).status_code == 503
