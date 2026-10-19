"""Private FastMCP preparation server. No tool here can approve or execute a write."""

from typing import Literal
from uuid import uuid4

from fastmcp import FastMCP

from app.adapters.inbound.http.admin_schemas import (
    Category,
    DashboardInput,
    ProfilePatch,
    ProjectCreate,
    ProjectPatch,
    Slug,
)
from app.adapters.outbound.content import normalize_project, safe_url
from app.application.use_cases.admin_workspace import NAVIGATION, PreparationWorkspace


def create_admin_agent_tools(
    workspace: PreparationWorkspace, attachment: dict | None = None
) -> FastMCP:
    server = FastMCP(
        "PortfolioAdminReview",
        mask_error_details=True,
        strict_input_validation=True,
        instructions="Read current data and prepare changes for human review. All write tools only modify a private draft. Approval is available exclusively in the authenticated review UI.",
    )

    def normalize_article(candidate, changes, *, include_images=False):
        normalized = normalize_project(candidate, changes)
        if workspace.new_document_images and include_images:
            from html import escape

            html = normalized["body_html"]
            for asset in workspace.document_images.values():
                if asset["preview_url"] not in html:
                    html += f'<figure><img src="{asset["preview_url"]}" alt="{escape(asset["label"], quote=True)}"><figcaption>{escape(asset["label"])}</figcaption></figure>'
            normalized = normalize_project(normalized, {"body_html": html})
        return normalized

    @server.tool()
    async def read_admin_page(
        page: Literal["projects", "profile", "dashboard", "monitoring", "diagrams"],
    ) -> dict:
        """Inspect the current admin page, overlaying pending draft changes. Read before editing; preserve facts and metadata."""
        if page == "projects":
            return {
                "projects": [
                    {
                        k: p[k]
                        for k in (
                            "id",
                            "title",
                            "summary",
                            "year",
                            "project_type",
                            "status",
                            "archive",
                            "display_order",
                            "revision",
                        )
                        if k in p
                    }
                    for p in await workspace.read("project")
                ]
            }
        if page == "profile":
            return {"profile": await workspace.read("profile", "main")}
        if page == "dashboard":
            return {
                "dashboards": await workspace.read("dashboard"),
                "statistics": await workspace.store.read("statistics"),
            }
        return await workspace.store.read(page)

    @server.tool()
    async def get_project(project_id: Slug) -> dict:
        """Read the full project, including pending draft changes and original evidence."""
        project = await workspace.read("project", project_id)
        if project is None:
            raise ValueError("Project not found")
        return project

    @server.tool()
    async def create_project(project: ProjectCreate) -> dict:
        """Prepare a new project. Supply evidenced year/context explicitly. Draft is the default publication status; published requires the user's request. Existing IDs cannot be overwritten."""
        data = project.model_dump()
        # An omitted/default empty HTML field must not erase supplied sections.
        content = (
            {"body_html": data["body_html"]}
            if data["body_html"]
            else {"sections": data["sections"]}
        )
        data = normalize_article(data, {**content, "thumbnail": data["thumbnail"]}, include_images=True)
        data.update(revision=0, display_order=0)
        return await workspace.stage("project", project.id, data, create=True)

    @server.tool()
    async def update_project(project_id: Slug, changes: ProjectPatch) -> dict:
        """Revise an existing project or the active candidate. Change only requested fields. HTML and structured article sections stay synchronized. Archive/restore/publish use this same approval path."""
        current = await workspace.read("project", project_id)
        if current is None:
            raise ValueError("Project not found")
        patch = changes.model_dump(exclude_unset=True)
        candidate = normalize_article({**current, **patch}, patch, include_images=bool({"body_html", "sections"} & patch.keys()))
        return await workspace.stage("project", project_id, candidate)

    @server.tool()
    async def reorder_projects(
        category: Category, project_ids: list[Slug], include_archived: bool = False
    ) -> dict:
        """Prepare complete visible category order. By default omit archived IDs; their hidden slots are preserved. Read projects first."""
        return await workspace.reorder(category, project_ids, include_archived)

    @server.tool()
    async def update_account_profile(changes: ProfilePatch) -> dict:
        """Prepare Account Profile edits. Preserve unmentioned fields and never invent employment or credentials. Does not change sign-in permissions."""
        current = await workspace.read("profile", "main")
        if current is None:
            raise ValueError("Account Profile is not initialized")
        patch = changes.model_dump(exclude_unset=True)
        for field in ("resume_url", "linkedin", "github"):
            if field in patch and not safe_url(patch[field] or ""):
                raise ValueError("Profile links must use HTTPS or local paths")
        if patch.get("photo_base64") and not patch["photo_base64"].startswith(
            ("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")
        ):
            raise ValueError("Use a PNG/JPEG/WebP data image for the profile photo")
        return await workspace.stage("profile", "main", {**current, **patch})

    @server.tool()
    async def create_dashboard(dashboard_id: Slug, dashboard: DashboardInput) -> dict:
        """Prepare a new admin analytics dashboard from supported visitor metrics. Cannot run SQL, arbitrary scripts or modify external Grafana."""
        return await workspace.stage(
            "dashboard", dashboard_id, {"id": dashboard_id, **dashboard.model_dump()}, create=True
        )

    @server.tool()
    async def update_dashboard(dashboard_id: Slug, dashboard: DashboardInput) -> dict:
        """Prepare edits to a dashboard, including widget titles, metric/chart, order, widths and path filter. Read the current definition first."""
        current = await workspace.read("dashboard", dashboard_id)
        if current is None:
            raise ValueError("Dashboard not found")
        return await workspace.stage(
            "dashboard", dashboard_id, {**current, **dashboard.model_dump()}
        )

    @server.tool()
    async def delete_dashboard(dashboard_id: Slug) -> dict:
        """Prepare deletion of a dashboard configuration, never analytics records. Requires review approval."""
        return await workspace.stage("dashboard", dashboard_id, None)

    @server.tool()
    async def navigate_admin_page(
        page: Literal["projects", "profile", "dashboard", "monitoring", "diagrams"],
    ) -> dict:
        """Navigate to an allowed internal admin page without changing data or abandoning the active draft."""
        workspace.navigation = NAVIGATION[page]
        return {"navigate_to": workspace.navigation}

    @server.tool()
    async def remove_draft_change(
        resource: Literal[
            "project", "project_order", "profile", "dashboard", "media", "notification"
        ],
        target: str,
    ) -> dict:
        """Undo one proposed operation in the private draft. Never changes live records."""
        return workspace.remove(resource, target)

    @server.tool()
    async def prepare_media_upload() -> dict:
        """Prepare the image attached to this chat for upload after approval. Uses pinned, validated uploaded bytes, never a model-supplied URL. Approve the upload before inserting its resulting URL into an article."""
        if not attachment:
            raise ValueError("Attach a PNG, JPEG or WebP image first")
        return await workspace.stage("media", attachment["sha256"], attachment, create=True)

    @server.tool()
    async def send_admin_alert(subject: str, message: str) -> dict:
        """Prepare an SNS notification preview only when the user explicitly requests a notification. The review must be approved before publishing. Published is not confirmed email delivery."""
        if not subject or len(subject.encode()) >= 100 or any(ord(c) < 32 for c in subject):
            raise ValueError("Subject must contain 1-99 UTF-8 bytes without control characters")
        if not message or len(message.encode()) > 50000:
            raise ValueError("Notification body must contain 1-50000 bytes")
        existing = next((o for o in workspace.operations if o["resource"] == "notification"), None)
        return await workspace.stage(
            "notification",
            existing["target"] if existing else str(uuid4()),
            {"subject": subject, "message": message},
            create=not bool(existing),
        )

    return server
