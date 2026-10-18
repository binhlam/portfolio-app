from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.inbound.http import admin_session
from app.adapters.inbound.http.admin_agent_routes import create_admin_agent_router
from app.adapters.inbound.http.analytics_routes import router as analytics_router
from app.application.ports.admin_agent import AdminAgentResult, AdminAgentStep, AdminAgentToolCall
from app.application.ports.document_parser import DocumentParserPort
from app.application.use_cases.admin_agent import (
    AdminAgentExecutionError,
    AdminAgentUseCase,
)
from app.application.use_cases.projects import GetProject, SaveProject


@pytest.fixture
async def agent_client(monkeypatch):
    role = SimpleNamespace(value="admin")

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def scalar(self, statement):
            return SimpleNamespace(role=role.value) if role.value else None

    app = FastAPI()
    app.state.sessions = Session
    app.state.admin_sessions = {}
    app.state.google_client_id = "test-client-id"
    app.include_router(analytics_router)

    use_case = MagicMock(spec=AdminAgentUseCase)
    document_parser = MagicMock(spec=DocumentParserPort)
    get_project = MagicMock(spec=GetProject)
    save_project = MagicMock(spec=SaveProject)

    app.include_router(
        create_admin_agent_router(
            admin_agent_use_case=use_case,
            document_parser=document_parser,
            get_project=get_project,
            save_project=save_project,
        )
    )

    verifier = MagicMock(return_value={"email": "admin@example.com", "email_verified": True})
    monkeypatch.setattr(admin_session.id_token, "verify_oauth2_token", verifier)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        yield client, app, use_case, document_parser, get_project, save_project


@pytest.mark.asyncio
async def test_admin_agent_chat_requires_admin_session(agent_client):
    client, _, _, _, _, _ = agent_client
    response = await client.post("/api/admin/agent/chat", json={"command": "Draft project"})
    assert response.status_code == 401
    assert "Admin sign-in required" in response.text


@pytest.mark.asyncio
async def test_admin_agent_chat_success(agent_client):
    client, _, use_case, _, _, _ = agent_client

    # Authenticate admin session
    login_resp = await client.post("/api/analytics/login", json={"credential": "valid-token"})
    assert login_resp.status_code == 200

    step = AdminAgentStep(
        step=1,
        thought="Archiving project tiki-warehouse-operations",
        tool_call=AdminAgentToolCall("c1", "toggle_archive_project", {"project_id": "tiki", "is_archived": True}),
        tool_result={"status": "success"},
        duration_ms=45,
    )
    result = AdminAgentResult(
        trace_id="agent-trace-aabb1122",
        answer="Successfully archived project tiki.",
        iterations=[step],
        total_latency_ms=120,
        prompt_tokens=100,
        completion_tokens=50,
        status="success",
    )
    use_case.execute = AsyncMock(return_value=result)

    response = await client.post(
        "/api/admin/agent/chat",
        json={"command": "Archive tiki"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["trace_id"] == "agent-trace-aabb1122"
    assert data["answer"] == "Successfully archived project tiki."
    assert len(data["iterations"]) == 1
    assert data["iterations"][0]["thought"] == "Archiving project tiki-warehouse-operations"


@pytest.mark.asyncio
async def test_admin_agent_chat_failure_returns_trace_id_for_triage(agent_client):
    client, _, use_case, _, _, _ = agent_client

    # Authenticate admin session
    login_resp = await client.post("/api/analytics/login", json={"credential": "valid-token"})
    assert login_resp.status_code == 200

    step = AdminAgentStep(
        step=1,
        thought="Failing step",
        tool_call=AdminAgentToolCall("c-err", "create_draft_project", {}),
        tool_result=None,
        duration_ms=10,
        error_message="Database constraint error",
    )
    use_case.execute = AsyncMock(
        side_effect=AdminAgentExecutionError("Database constraint error", trace_id="agent-trace-err99", steps=[step])
    )

    response = await client.post(
        "/api/admin/agent/chat",
        json={"command": "Invalid draft"},
    )
    assert response.status_code == 500
    data = response.json()
    detail = data.get("detail", {})
    assert detail.get("code") == "agent_execution_error"
    assert detail.get("trace_id") == "agent-trace-err99"
    assert "Database constraint error" in detail.get("message", "")


@pytest.mark.asyncio
async def test_admin_agent_chat_upload_success(agent_client):
    client, _, use_case, document_parser, _, _ = agent_client
    from app.application.ports.document_parser import ParsedDocument

    login_resp = await client.post("/api/analytics/login", json={"credential": "valid-token"})
    assert login_resp.status_code == 200

    parsed_doc = ParsedDocument(
        filename="case-study.docx",
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        text_content="Modernized warehouse fulfillment with microservices.",
    )
    document_parser.parse_document = AsyncMock(return_value=parsed_doc)

    result = AdminAgentResult(
        trace_id="agent-trace-upload123",
        answer="Synthesized draft from case-study.docx.",
        iterations=[],
        total_latency_ms=300,
        prompt_tokens=150,
        completion_tokens=80,
        status="success",
        draft_preview={
            "project_id": "lf-modern",
            "title": "LF Modernization",
            "summary": "Summary",
            "body_html": "<p>Content</p>",
            "is_draft": True,
        },
    )
    use_case.execute = AsyncMock(return_value=result)

    files = {"file": ("case-study.docx", b"mock binary docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    data = {"command": "Synthesize this project"}

    response = await client.post("/api/admin/agent/chat-upload", data=data, files=files)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["trace_id"] == "agent-trace-upload123"
    assert res_data["draft_preview"]["project_id"] == "lf-modern"
    assert res_data["draft_preview"]["is_draft"] is True


@pytest.mark.asyncio
async def test_admin_agent_approve_draft_success(agent_client):
    client, _, _, _, get_project, save_project = agent_client
    from app.domain.project import Project

    login_resp = await client.post("/api/analytics/login", json={"credential": "valid-token"})
    assert login_resp.status_code == 200

    existing_draft = Project(
        id="draft-001",
        title="Draft Title",
        summary="A draft summary",
        year="2026",
        context="Academic",
        project_type="Academic project",
        technologies=("Python",),
        thumbnail="/images/thumb.png",
        contributions=("Author",),
        sections=(),
        evidence=(),
        limitations=(),
        status="draft",
        body_html="<p>Draft body</p>",
        archive=True,
        display_order=0,
    )
    get_project.execute = AsyncMock(return_value=existing_draft)
    save_project.execute = AsyncMock(return_value=replace(existing_draft, status="published", archive=False))

    response = await client.post(
        "/api/admin/agent/approve-draft",
        json={"project_id": "draft-001"},
    )
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["status"] == "published"
    assert res_data["project_id"] == "draft-001"

