"""Private FastMCP preparation server. No tool here can approve or execute a write."""

from typing import Literal
from uuid import uuid4

from fastmcp import FastMCP

from app.adapters.inbound.http.admin_schemas import (
    BodyEdit,
    Category,
    DashboardInput,
    ProfilePatch,
    ProjectCreate,
    ProjectPatch,
    Slug,
)
from app.adapters.outbound.content import apply_body_edits, normalize_project, safe_url
from app.application.use_cases.admin_capabilities import ADMIN_CAPABILITIES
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
    async def describe_admin_capabilities() -> dict:
        """Discover use cases, tools, editable schemas and explicit integration limits for EVERY admin menu. Consult before claiming an operation is unsupported. All mutations require wizard approval."""
        return {"menus": ADMIN_CAPABILITIES, "editable_fields": {
            "project": list(ProjectPatch.model_fields), "profile": list(ProfilePatch.model_fields),
            "dashboard": list(DashboardInput.model_fields),
        }}

    @server.tool()
    async def search_admin_resources(
        resource: Literal["projects", "profile", "dashboard", "diagrams"],
        query: str = "", include_archived: bool = False,
        status: Literal["draft", "published"] | None = None,
        category: Category | None = None, limit: int = 20,
    ) -> dict:
        """Find exact IDs before editing. Case-insensitive search of current candidate data. Project searches include draft posts; archived posts are opt-in. Returns bounded results without image bytes. Diagram sources/catalogs remain repository-managed."""
        import json

        if len(query) > 500 or not 1 <= limit <= 100:
            raise ValueError("Use a query up to 500 characters and limit 1-100")
        if resource == "diagrams":
            catalog = await workspace.store.read("diagrams")
            items = [{**item, "catalog_path": group["path"]} for group in catalog["catalogs"] for item in group["items"]]
        elif resource == "profile":
            profile = await workspace.read("profile", "main")
            items = [profile] if profile else []
        else:
            items = await workspace.read("project" if resource == "projects" else "dashboard")
        matches = []
        for item in items:
            if resource == "projects" and (
                (item.get("archive") and not include_archived)
                or (status and item.get("status") != status)
                or (category and item.get("project_type") != category)
            ):
                continue
            public = {k: v for k, v in item.items() if k not in {"data_base64", "photo_base64", "encoded", "edit_url"}}
            if query.casefold() not in json.dumps(public, ensure_ascii=False).casefold():
                continue
            if resource == "projects":
                public = {k: v for k, v in public.items() if k not in {"body_html", "sections"}}
            matches.append(public)
        return {"matches": matches[:limit], "total": len(matches), "truncated": len(matches) > limit}

    @server.tool()
    async def read_analytics(path_filter: str = "") -> dict:
        """Read actual visitor statistics, optionally for one exact site path. Read-only; never modifies visitor records or executes supplied SQL."""
        if path_filter and (not path_filter.startswith("/") or len(path_filter) > 250 or any(c.isspace() for c in path_filter)):
            raise ValueError("Use an exact local path up to 250 characters")
        return await workspace.store.read("statistics", path_filter)

    @server.tool()
    async def inspect_system_monitoring() -> dict:
        """Inspect safe application/provider configuration and database reachability. Grafana API is NOT connected: cannot fetch external Grafana metrics or edit dashboards/alerts. A configured URL/key is not proof of provider health. Never returns secrets or changes infrastructure."""
        return await workspace.store.read("system_status")

    @server.tool()
    async def edit_profile_entry(
        section: Literal["experience", "education", "tech_stack"],
        action: Literal["add", "update", "remove", "move"],
        changes: dict | None = None, index: int | None = None, destination: int | None = None,
    ) -> dict:
        """Prepare one profile list-entry change without rebuilding or losing unrelated entries. Read the candidate first; indexes are zero-based. Add appends unless index supplied; move requires destination. Skills are tech_stack entries with category and items. Every change remains pending approval."""
        current = await workspace.read("profile", "main")
        if current is None:
            raise ValueError("Account Profile is not initialized")
        items = list(current.get(section) or [])
        if action == "add":
            position = len(items) if index is None else index
            if not 0 <= position <= len(items) or changes is None:
                raise ValueError("Supply entry fields and a valid insertion index")
            items.insert(position, changes)
        else:
            if index is None or not 0 <= index < len(items):
                raise ValueError("Read the profile and select a valid entry index")
            if action == "update":
                if changes is None:
                    raise ValueError("Supply the requested fields")
                items[index] = {**items[index], **changes}
            elif action == "remove":
                items.pop(index)
            else:
                if destination is None or not 0 <= destination < len(items):
                    raise ValueError("Supply a valid destination index")
                items.insert(destination, items.pop(index))
        patch = ProfilePatch.model_validate({section: items}).model_dump(exclude_unset=True)
        return await workspace.stage("profile", "main", {**current, **patch})

    @server.tool()
    async def edit_dashboard_widget(
        dashboard_id: Slug, action: Literal["add", "update", "remove", "move"],
        widget_id: str, changes: dict | None = None, destination: int | None = None,
    ) -> dict:
        """Prepare a single widget edit while preserving all other dashboard settings/widgets. Identify existing widgets by ID, add supplies metric/chart/title/width; move uses a zero-based destination. Metric/chart compatibility and unique IDs are validated. Remove the last widget by deleting the dashboard instead."""
        current = await workspace.read("dashboard", dashboard_id)
        if current is None:
            raise ValueError("Dashboard not found")
        items = list(current["widgets"])
        index = next((i for i, w in enumerate(items) if w["id"] == widget_id), None)
        if action == "add":
            if index is not None:
                raise ValueError("Widget ID already exists")
            items.append({**(changes or {}), "id": widget_id})
        elif index is None:
            raise ValueError("Widget not found")
        elif action == "update":
            if changes is None or "id" in changes:
                raise ValueError("Supply fields without changing widget ID")
            items[index] = {**items[index], **changes}
        elif action == "remove":
            items.pop(index)
        else:
            if destination is None or not 0 <= destination < len(items):
                raise ValueError("Supply a valid destination index")
            items.insert(destination, items.pop(index))
        definition = {k: v for k, v in current.items() if k not in {"id", "revision"}}
        definition["widgets"] = items
        validated = DashboardInput.model_validate(definition).model_dump()
        return await workspace.stage("dashboard", dashboard_id, {**current, **validated})

    @server.tool()
    async def use_diagram_in_project(
        project_id: Slug, diagram_name: str, catalog_path: str,
        placement: Literal["thumbnail", "append"] = "append",
    ) -> dict:
        """Prepare reuse of a real catalog diagram in an article or as thumbnail. Read/search the catalog first for exact name and catalog path. Uses the catalog's local PNG asset, never fabricated or arbitrary URLs. Does not rewrite PlantUML files."""
        from html import escape

        current = await workspace.read("project", project_id)
        if current is None:
            raise ValueError("Project not found")
        catalog = await workspace.store.read("diagrams")
        matches = [d for group in catalog["catalogs"] if group["path"] == catalog_path for d in group["items"] if d["name"] == diagram_name]
        if len(matches) != 1:
            raise ValueError("Select one existing diagram from its exact catalog")
        diagram = matches[0]
        url = diagram.get("png_asset", "")
        if not url.startswith("/images/") or not safe_url(url, image=True):
            raise ValueError("Diagram has no reusable image asset")
        body = current.get("body_html") or normalize_project(current, {"sections": current.get("sections", [])})["body_html"]
        patch = {"thumbnail": url} if placement == "thumbnail" else {
            "body_html": body + f'<figure><img src="{escape(url, quote=True)}" alt="{escape(diagram["title"], quote=True)}"></figure>'
        }
        return await workspace.stage("project", project_id, normalize_project({**current, **patch}, patch))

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
        result = await workspace.store.read(page)
        if page == "diagrams":
            return {**result, "catalogs": [
                {**group, "items": [{k: v for k, v in item.items() if k not in {"encoded", "edit_url", "png_url", "svg_url"}} for item in group["items"]]}
                for group in result["catalogs"]
            ]}
        return result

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
    async def edit_project_body(project_id: Slug, edits: list[BodyEdit]) -> dict:
        """Change part of an existing article body without resending the whole body. Prefer this over update_project body_html for long articles. Read get_project first and copy each `find` exactly from its body_html (including tags); each must match exactly once. Actions: replace, insert_before, insert_after, delete. Edits apply in order. Sections stay synchronized."""
        if not 1 <= len(edits) <= 20:
            raise ValueError("Provide between 1 and 20 edits.")
        current = await workspace.read("project", project_id)
        if current is None:
            raise ValueError("Project not found")
        body_html = apply_body_edits(current.get("body_html") or "", [e.model_dump() for e in edits])
        candidate = normalize_article(current, {"body_html": body_html}, include_images=True)
        return await workspace.stage("project", project_id, candidate)

    @server.tool()
    async def reorder_projects(
        category: Category, project_ids: list[Slug], include_archived: bool = False
    ) -> dict:
        """Prepare complete visible category order. By default omit archived IDs; their hidden slots are preserved. Read projects first."""
        return await workspace.reorder(category, project_ids, include_archived)

    @server.tool()
    async def update_account_profile(changes: ProfilePatch) -> dict:
        """Prepare Account Profile edits (contact, about, experience, education, technical skills). Read profile first. List fields replace that whole list: to add/edit/remove one entry, merge with the current candidate and retain all unrelated entries and keys. Preserve unmentioned fields and never invent employment or credentials. Use prepare_profile_photo for an attached image. Does not change sign-in permissions."""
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
        page: Literal["projects", "profile", "dashboard", "monitoring", "diagrams", "observability"],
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

    def pinned_image(image_id):
        selected = image_id or (attachment["sha256"] if attachment else None)
        if selected is None and len(workspace.document_images) == 1:
            selected = next(iter(workspace.document_images))
        asset = workspace.document_images.get(selected)
        if asset is None:
            raise ValueError("Attach a PNG, JPEG or WebP image, or select an image pinned to this review")
        return asset

    @server.tool()
    async def prepare_profile_photo(image_id: str | None = None) -> dict:
        """Prepare the attached image as the Account Profile photo in ONE review. Pins validated bytes; uploads and saves the CDN URL only after wizard approval. Can be refined with contact, experience, education and skills edits in the same profile draft. image_id selects an existing review image when no new attachment is supplied."""
        current = await workspace.read("profile", "main")
        if current is None:
            raise ValueError("Account Profile is not initialized")
        asset = pinned_image(image_id)
        return await workspace.stage("profile", "main", {**current, "photo_base64": asset["preview_url"]})

    @server.tool()
    async def prepare_project_thumbnail(project_id: Slug, image_id: str | None = None) -> dict:
        """Prepare the attached image as this project's thumbnail in ONE review. Read the project first to identify the requested post. Uses server-pinned bytes; no upload or live edit happens until wizard approval. Refine the same candidate before approval. image_id selects a pinned SHA-256 when revising without a new attachment. Never invent a CDN URL."""
        current = await workspace.read("project", project_id)
        if current is None:
            raise ValueError("Project not found")
        asset = pinned_image(image_id)
        patch = {"thumbnail": asset["preview_url"]}
        candidate = normalize_project({**current, **patch}, patch)
        return await workspace.stage("project", project_id, candidate)

    @server.tool()
    async def read_uploaded_media() -> dict:
        """Read successful upload receipts from this authenticated conversation. Use an actual returned CDN URL when referring to a previously approved standalone upload. No bytes or uploads from other conversations are exposed."""
        return {"uploads": workspace.uploaded_media}

    @server.tool()
    async def prepare_media_upload() -> dict:
        """Prepare the image attached to this chat for upload after approval. Uses pinned, validated uploaded bytes, never a model-supplied URL. For a project thumbnail, use prepare_project_thumbnail instead so the upload and thumbnail change share one approval."""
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
