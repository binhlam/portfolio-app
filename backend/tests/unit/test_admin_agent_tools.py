import io
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.adapters.inbound.mcp.admin_agent_tools import create_admin_agent_tools
from app.adapters.outbound.alert.sns_alert import SnsAlertAdapter
from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.application.use_cases.projects import GetProject, SaveProject
from app.domain.project import Project, ProjectNotFound


@pytest.fixture
def sample_project():
    return Project(
        id="test-proj",
        title="Test Project",
        summary="Summary of project",
        year="2026",
        context="Context",
        project_type="Academic project",
        technologies=("Python",),
        thumbnail="/images/test.png",
        contributions=(),
        sections=(),
        evidence=(),
        limitations=(),
        status="published",
        body_html="<p>Test</p>",
        archive=False,
    )


@pytest.mark.asyncio
async def test_create_draft_project_tool():
    get_project = MagicMock(spec=GetProject)
    save_project = MagicMock(spec=SaveProject)
    save_project.execute = AsyncMock(side_effect=lambda p: p)
    media_storage = MagicMock(spec=MediaStorageAdapter)
    alert_adapter = MagicMock(spec=SnsAlertAdapter)

    _, tools_map = create_admin_agent_tools(get_project, save_project, media_storage, alert_adapter)

    result = await tools_map["create_draft_project"](
        id="new-agent-draft",
        title="New Agent Draft",
        category="Professional project",
        summary="A draft created by the Admin Agent",
        body_html="<p>Body with <img src='/images/arch.png'/></p>",
        technologies=["Python", "FastMCP"],
    )

    assert result["status"] == "created"
    assert result["project_id"] == "new-agent-draft"
    assert result["title"] == "New Agent Draft"
    assert result["is_draft"] is True
    assert save_project.execute.called
    saved_entity: Project = save_project.execute.call_args[0][0]
    assert saved_entity.status == "draft"
    assert saved_entity.archive is False
    assert saved_entity.thumbnail == "/images/arch.png"


@pytest.mark.asyncio
async def test_toggle_archive_project_tool(sample_project):
    get_project = MagicMock(spec=GetProject)
    get_project.execute = AsyncMock(return_value=sample_project)
    save_project = MagicMock(spec=SaveProject)
    save_project.execute = AsyncMock(side_effect=lambda p: p)
    media_storage = MagicMock(spec=MediaStorageAdapter)
    alert_adapter = MagicMock(spec=SnsAlertAdapter)

    _, tools_map = create_admin_agent_tools(get_project, save_project, media_storage, alert_adapter)

    # Archive project
    result = await tools_map["toggle_archive_project"](project_id="test-proj", is_archived=True)
    assert result["status"] == "success"
    assert result["project_id"] == "test-proj"
    assert result["is_archived"] is True
    saved_entity: Project = save_project.execute.call_args[0][0]
    assert saved_entity.archive is True


@pytest.mark.asyncio
async def test_toggle_archive_nonexistent_project_raises():
    get_project = MagicMock(spec=GetProject)
    get_project.execute = AsyncMock(side_effect=ProjectNotFound("nonexistent"))
    save_project = MagicMock(spec=SaveProject)
    media_storage = MagicMock(spec=MediaStorageAdapter)
    alert_adapter = MagicMock(spec=SnsAlertAdapter)

    _, tools_map = create_admin_agent_tools(get_project, save_project, media_storage, alert_adapter)

    with pytest.raises(ValueError, match="does not exist"):
        await tools_map["toggle_archive_project"](project_id="nonexistent", is_archived=True)


@pytest.mark.asyncio
async def test_upload_media_to_s3_tool():
    get_project = MagicMock(spec=GetProject)
    save_project = MagicMock(spec=SaveProject)
    media_storage = MagicMock(spec=MediaStorageAdapter)
    media_storage.upload_from_url = MagicMock(
        return_value={"cdn_url": "https://cdn.lbapps.dev/images/arch.png", "storage": "s3"}
    )
    alert_adapter = MagicMock(spec=SnsAlertAdapter)

    _, tools_map = create_admin_agent_tools(get_project, save_project, media_storage, alert_adapter)

    result = await tools_map["upload_media_to_s3"](
        source_url="https://example.com/arch.png",
        filename="arch.png",
    )

    assert result["status"] == "uploaded"
    assert result["cdn_url"] == "https://cdn.lbapps.dev/images/arch.png"
    assert result["filename"] == "arch.png"
    media_storage.upload_from_url.assert_called_once_with(source_url="https://example.com/arch.png", filename="arch.png")


@pytest.mark.asyncio
async def test_send_admin_alert_tool():
    get_project = MagicMock(spec=GetProject)
    save_project = MagicMock(spec=SaveProject)
    media_storage = MagicMock(spec=MediaStorageAdapter)
    alert_adapter = MagicMock(spec=SnsAlertAdapter)
    alert_adapter.send_alert = AsyncMock(return_value={"status": "delivered", "message_id": "msg-12345", "mode": "aws_sns"})

    _, tools_map = create_admin_agent_tools(get_project, save_project, media_storage, alert_adapter)

    result = await tools_map["send_admin_alert"](
        subject="[Test Alert] Project Created",
        message="A new project draft was created.",
    )

    assert result["status"] == "delivered"
    assert result["message_id"] == "msg-12345"
    alert_adapter.send_alert.assert_called_once_with(
        subject="[Test Alert] Project Created",
        message="A new project draft was created.",
    )
