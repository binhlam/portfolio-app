from __future__ import annotations

import logging
from typing import Annotated, Any, Literal
from fastmcp import FastMCP
from pydantic import Field

from app.adapters.outbound.alert.sns_alert import SnsAlertAdapter
from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.application.use_cases.projects import GetProject, SaveProject
from app.domain.project import Project, ProjectNotFound

logger = logging.getLogger("admin.agent.tools")

SlugId = Annotated[str, Field(min_length=1, max_length=100, description="Project slug identifier")]
ProjectTitle = Annotated[str, Field(min_length=1, max_length=200, description="Project display title")]
ProjectCategory = Literal["Academic project", "Professional project"]


def create_admin_agent_tools(
    get_project: GetProject,
    save_project: SaveProject,
    media_storage: MediaStorageAdapter,
    alert_adapter: SnsAlertAdapter,
) -> tuple[FastMCP, dict[str, Any]]:
    """Creates FastMCP server and tool execution gateway for Admin AI Agent."""
    server = FastMCP(
        "AdminAgent",
        instructions="Autonomous CMS and AWS operations: drafting projects, archiving, S3 media uploads, and SNS alerts.",
    )

    @server.tool(name="create_draft_project")
    async def create_draft_project_tool(
        id: SlugId,
        title: ProjectTitle,
        category: ProjectCategory,
        summary: str,
        body_html: str,
        technologies: list[str],
    ) -> dict[str, Any]:
        """Create a new project draft in the CMS. Status is set to draft and archive to false.

        Args:
            id: Unique slug identifier for the project (e.g. 'fastapi-clean-architecture-mcp').
            title: Human-readable project title.
            category: Either 'Academic project' or 'Professional project'.
            summary: Brief 1-2 sentence overview of the project.
            body_html: Rich article content including headings, paragraphs, and embedded image tags.
            technologies: List of technology tags associated with the project.
        """
        # Determine thumbnail: first image in body_html or empty
        import re
        img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', body_html)
        thumbnail = img_match.group(1) if img_match else ""

        project = Project(
            id=id.strip(),
            title=title.strip(),
            summary=summary.strip(),
            year="2026",
            context="Autonomous Admin Agent Draft",
            project_type=category,
            technologies=tuple(technologies),
            thumbnail=thumbnail,
            contributions=(),
            sections=(),
            evidence=(),
            limitations=(),
            status="draft",
            body_html=body_html,
            archive=False,
            display_order=999,
        )
        saved = await save_project.execute(project)
        logger.info("Admin Agent created draft project: %s", saved.id)
        return {
            "status": "created",
            "project_id": saved.id,
            "title": saved.title,
            "project_type": saved.project_type,
            "summary": saved.summary,
            "body_html": saved.body_html,
            "technologies": list(saved.technologies),
            "is_draft": True,
        }

    @server.tool(name="toggle_archive_project")
    async def toggle_archive_project_tool(
        project_id: SlugId,
        is_archived: bool,
    ) -> dict[str, Any]:
        """Archive or restore an existing project in the CMS.

        Args:
            project_id: Slug ID of the project to archive or restore.
            is_archived: True to archive (hide from public view), False to restore.
        """
        try:
            existing = await get_project.execute(project_id)
        except ProjectNotFound as exc:
            raise ValueError(f"Project '{project_id}' does not exist.") from exc

        # Create updated project with toggled archive flag
        updated = Project(
            id=existing.id,
            title=existing.title,
            summary=existing.summary,
            year=existing.year,
            context=existing.context,
            project_type=existing.project_type,
            technologies=existing.technologies,
            thumbnail=existing.thumbnail,
            contributions=existing.contributions,
            sections=existing.sections,
            evidence=existing.evidence,
            limitations=existing.limitations,
            status=existing.status,
            body_html=existing.body_html,
            archive=is_archived,
            display_order=existing.display_order,
        )
        saved = await save_project.execute(updated)
        logger.info("Admin Agent set archive=%s for project %s", is_archived, saved.id)
        return {
            "status": "success",
            "project_id": saved.id,
            "is_archived": saved.archive,
        }

    @server.tool(name="upload_media_to_s3")
    async def upload_media_to_s3_tool(
        source_url: str,
        filename: str,
    ) -> dict[str, Any]:
        """Download an image from a URL or data URI and upload it to AWS S3 / CloudFront CDN.

        Args:
            source_url: HTTP URL or data URI of the image/diagram to upload.
            filename: Target filename for the asset (e.g. 'fastapi-mcp-architecture.png').
        """
        try:
            result = media_storage.upload_from_url(source_url=source_url, filename=filename)
            logger.info("Admin Agent uploaded media %s -> %s", filename, result.get("cdn_url"))
            return {
                "status": "uploaded",
                "cdn_url": result.get("cdn_url", ""),
                "filename": filename,
                "storage": result.get("storage", ""),
            }
        except Exception as exc:
            logger.error("Failed to upload media to S3: %s", exc)
            raise RuntimeError(f"Failed to upload media: {exc}") from exc

    @server.tool(name="send_admin_alert")
    async def send_admin_alert_tool(
        subject: str,
        message: str,
    ) -> dict[str, Any]:
        """Publish an operational alert notification to the site administrator via AWS SNS.

        Args:
            subject: Brief summary for the notification email subject (max 100 characters).
            message: Markdown or plain text message describing the action taken or system status.
        """
        result = await alert_adapter.send_alert(subject=subject, message=message)
        logger.info("Admin Agent sent alert: %s", result.get("message_id"))
        return {
            "status": "delivered",
            "message_id": result.get("message_id", ""),
            "mode": result.get("mode", "aws_sns"),
        }

    # Helper dispatcher for direct in-process execution
    tools_map = {
        "create_draft_project": create_draft_project_tool,
        "toggle_archive_project": toggle_archive_project_tool,
        "upload_media_to_s3": upload_media_to_s3_tool,
        "send_admin_alert": send_admin_alert_tool,
    }

    return server, tools_map
