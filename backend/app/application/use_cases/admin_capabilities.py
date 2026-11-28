"""Explicit capability inventory; unsupported external operations are never advertised."""

ADMIN_CAPABILITIES = {
    "projects": {
        "read": ["search/filter all posts, drafts and archived posts", "read complete candidate or live article"],
        "prepare": ["create draft from supplied text/PDF/Word, including embedded images", "edit every ProjectPatch field", "targeted exact-match article body edits", "publish/unpublish", "archive/restore", "change category", "reorder within category", "set/remove thumbnail", "attach existing diagram or new image"],
        "tools": ["search_admin_resources", "get_project", "create_project", "update_project", "edit_project_body", "prepare_project_thumbnail", "reorder_projects", "use_diagram_in_project"],
        "unsupported": ["permanent post deletion", "rename existing project ID"],
    },
    "profile": {
        "read": ["read current profile, overlay pending revisions"],
        "prepare": ["name/title/about", "email/phone/LinkedIn/GitHub/resume link", "set/remove profile photo", "add/edit/remove/reorder experience", "add/edit/remove/reorder education and achievements", "add/edit/remove/reorder skill categories and tags", "import evidenced profile data from PDF/Word"],
        "tools": ["read_admin_page", "update_account_profile", "edit_profile_entry", "prepare_profile_photo"],
        "unsupported": ["change login identity, OAuth permissions or user roles"],
    },
    "dashboard": {
        "read": ["visitor totals, daily views, countries and per-post statistics", "filter statistics by path", "read configured dashboard definitions"],
        "prepare": ["create/update/delete dashboard", "edit title/description/path filter", "add/edit/remove/reorder widgets", "change supported metric/chart/width"],
        "tools": ["read_analytics", "create_dashboard", "update_dashboard", "delete_dashboard", "edit_dashboard_widget"],
        "unsupported": ["arbitrary SQL, scripts or deleting analytics history"],
    },
    "diagrams": {
        "read": ["search catalog by project, title or diagram kind", "inspect existing diagram and source links"],
        "prepare": ["upload a standalone diagram image", "use catalog diagram in a post or as its thumbnail"],
        "tools": ["search_admin_resources", "read_admin_page", "prepare_media_upload", "use_diagram_in_project"],
        "unsupported": ["edit/delete repository-managed PlantUML sources or catalog manifests at runtime"],
    },
    "monitoring": {
        "read": ["inspect configured monitoring integration", "check application database reachability", "report configured versus unverified provider connections"],
        "prepare": [],
        "tools": ["inspect_system_monitoring"],
        "unsupported": ["Grafana API is not connected: no live Grafana metrics queries, dashboard edits or alert edits", "restart services, change AWS resources, IAM or .env"],
    },
    "observability": {
        "read": ["open the Langfuse project with agent traces, token usage, cost and tool calls"],
        "prepare": [],
        "tools": ["navigate_admin_page"],
        "unsupported": ["Langfuse API is not connected: no reading traces, token or cost figures through chat", "change Langfuse settings, model prices or retention"],
    },
    "workspace": {
        "read": ["navigate every admin menu", "inspect available capabilities and fields", "read successful upload receipts in this conversation"],
        "prepare": ["refine/remove draft operations", "prepare explicitly requested SNS alert"],
        "tools": ["navigate_admin_page", "describe_admin_capabilities", "read_uploaded_media", "remove_draft_change", "send_admin_alert"],
        "unsupported": ["approval through chat: only the authenticated wizard can approve", "guarantee SNS email delivery", "sign out or alter authorization through a model tool"],
    },
}
