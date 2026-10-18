from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.adapters.inbound.http import admin_session
from app.adapters.inbound.http.admin_agent_routes import create_admin_agent_router
from app.adapters.inbound.http.analytics_routes import router as analytics_router
from app.application.ports.admin_agent import AdminAgentResult, AdminAgentStep, AdminAgentToolCall
from app.application.use_cases.admin_agent import (
    AdminAgentExecutionError,
    AdminAgentUseCase,
)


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
    app.include_router(create_admin_agent_router(use_case))

    verifier = MagicMock(return_value={"email": "admin@example.com", "email_verified": True})
    monkeypatch.setattr(admin_session.id_token, "verify_oauth2_token", verifier)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        yield client, app, use_case


@pytest.mark.asyncio
async def test_admin_agent_chat_requires_admin_session(agent_client):
    client, _, _ = agent_client
    response = await client.post("/api/admin/agent/chat", json={"command": "Draft project"})
    assert response.status_code == 401
    assert "Admin sign-in required" in response.text


@pytest.mark.asyncio
async def test_admin_agent_chat_success(agent_client):
    client, _, use_case = agent_client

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
    client, _, use_case = agent_client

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
