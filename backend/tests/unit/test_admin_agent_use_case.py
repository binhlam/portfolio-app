import json
import logging
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.application.ports.admin_agent import (
    AdminAgentModelPort,
    AdminAgentModelTurn,
    AdminAgentStep,
    AdminAgentToolCall,
    AgentMetricsPort,
)
from app.application.use_cases.admin_agent import (
    AdminAgentExecutionError,
    AdminAgentUseCase,
)


@pytest.mark.asyncio
async def test_admin_agent_use_case_react_flow(caplog):
    caplog.set_level(logging.INFO, logger="admin.agent")

    # Turn 1: Model decides to call upload_media_to_s3
    call_1 = AdminAgentToolCall(
        id="call-1",
        name="upload_media_to_s3",
        arguments={"source_url": "https://example.com/arch.png", "filename": "arch.png"},
    )
    turn_1 = AdminAgentModelTurn(
        thought="Uploading diagram to S3 first to obtain CDN URL.",
        calls=(call_1,),
        text="",
        prompt_tokens=150,
        completion_tokens=40,
    )

    # Turn 2: Model creates project draft using CDN URL
    call_2 = AdminAgentToolCall(
        id="call-2",
        name="create_draft_project",
        arguments={
            "id": "test-draft",
            "title": "Test Draft",
            "category": "Academic project",
            "summary": "Summary",
            "body_html": "<img src='https://cdn.lbapps.dev/images/arch.png'/>",
            "technologies": ["Python"],
        },
    )
    turn_2 = AdminAgentModelTurn(
        thought="Creating project draft with embedded CDN image.",
        calls=(call_2,),
        text="",
        prompt_tokens=220,
        completion_tokens=60,
    )

    # Turn 3: Final synthesis
    turn_3 = AdminAgentModelTurn(
        thought="All actions completed.",
        calls=(),
        text="Successfully uploaded the diagram and created project draft 'test-draft'.",
        prompt_tokens=280,
        completion_tokens=50,
    )

    model = MagicMock(spec=AdminAgentModelPort)
    model.react_step = AsyncMock(side_effect=[turn_1, turn_2, turn_3])

    async def mock_tool_runner(name: str, arguments: dict):
        if name == "upload_media_to_s3":
            return {"status": "uploaded", "cdn_url": "https://cdn.lbapps.dev/images/arch.png"}
        if name == "create_draft_project":
            return {"status": "created", "project_id": "test-draft"}
        return {}

    metrics = MagicMock(spec=AgentMetricsPort)

    use_case = AdminAgentUseCase(
        model=model,
        tool_runner=mock_tool_runner,
        available_tools=[{"name": "upload_media_to_s3"}, {"name": "create_draft_project"}],
        metrics=metrics,
    )

    result = await use_case.execute(
        user_command="Draft test-draft with diagram",
        user_email="admin@test.com",
    )

    # Assertions
    assert result.status == "success"
    assert result.trace_id.startswith("agent-trace-")
    assert "Successfully uploaded" in result.answer
    assert len(result.iterations) == 2
    assert result.iterations[0].tool_call.name == "upload_media_to_s3"
    assert result.iterations[1].tool_call.name == "create_draft_project"
    assert result.prompt_tokens == 150 + 220 + 280
    assert result.completion_tokens == 40 + 60 + 50

    # Verify metrics called
    assert metrics.record_command.called
    assert metrics.record_command.call_args[0][0] == "success"
    assert metrics.record_tool_call.call_count == 2

    # Verify OpenTelemetry GenAI structured JSON in log
    otel_records = [r for r in caplog.records if r.name == "admin.agent"]
    assert len(otel_records) >= 1
    log_data = json.loads(otel_records[-1].message)
    assert log_data["event"] == "admin_agent_execution"
    assert log_data["trace_id"] == result.trace_id
    assert log_data["user_email"] == "admin@test.com"
    assert log_data["gen_ai"]["system"] == "gemini"
    assert log_data["gen_ai"]["usage.total_tokens"] == result.prompt_tokens + result.completion_tokens
    assert len(log_data["iterations"]) == 2


@pytest.mark.asyncio
async def test_admin_agent_use_case_tool_failure_raises(caplog):
    caplog.set_level(logging.INFO, logger="admin.agent")

    call_1 = AdminAgentToolCall(
        id="call-fail",
        name="toggle_archive_project",
        arguments={"project_id": "unknown", "is_archived": True},
    )
    turn_1 = AdminAgentModelTurn(
        thought="Archiving unknown project.",
        calls=(call_1,),
        text="",
    )

    model = MagicMock(spec=AdminAgentModelPort)
    model.react_step = AsyncMock(return_value=turn_1)

    async def failing_tool_runner(name: str, arguments: dict):
        raise ValueError("Project 'unknown' not found.")

    metrics = MagicMock(spec=AgentMetricsPort)

    use_case = AdminAgentUseCase(
        model=model,
        tool_runner=failing_tool_runner,
        available_tools=[{"name": "toggle_archive_project"}],
        metrics=metrics,
    )

    with pytest.raises(AdminAgentExecutionError) as exc_info:
        await use_case.execute("Archive unknown", user_email="ops@test.com")

    err = exc_info.value
    assert err.trace_id.startswith("agent-trace-")
    assert "not found" in str(err)
    assert len(err.steps) == 1
    assert err.steps[0].error_message == "Project 'unknown' not found."

    assert metrics.record_command.called
    assert metrics.record_command.call_args[0][0] == "failure"
    assert metrics.record_tool_call.called
    assert metrics.record_tool_call.call_args[0] == ("toggle_archive_project", "failure")

    # Verify OTel error log
    otel_records = [r for r in caplog.records if r.name == "admin.agent"]
    assert len(otel_records) >= 1
    log_data = json.loads(otel_records[-1].message)
    assert log_data["status"] == "error"
    assert "error" in log_data
    assert log_data["trace_id"] == err.trace_id
