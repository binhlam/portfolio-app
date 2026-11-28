"""Read live state and stage projected results; never execute mutations here."""

import json
from copy import deepcopy

from app.application.ports.admin_workspace import AdminWorkspaceStore

NAVIGATION = {
    "dashboard": "/admin/analytics",
    "projects": "/admin/projects",
    "profile": "/admin/profile",
    "diagrams": "/admin/diagrams",
    "monitoring": "/admin/monitoring",
    "observability": "/admin/observability",
}


class PreparationWorkspace:
    def __init__(self, store: AdminWorkspaceStore, proposal: dict):
        self.store = store
        self.operations = deepcopy(proposal.get("operations", []))
        self.navigation = None
        self.uploaded_media = deepcopy(proposal.get("uploaded_media", []))
        self.document_images = {asset["sha256"]: deepcopy(asset) for op in self.operations for asset in op.get("assets", [])}
        self.new_document_images = False

    def add_document_images(self, images, proposal_id, *, append_to_article=True):
        self.new_document_images = self.new_document_images or append_to_article
        for source in images:
            asset = deepcopy(source)
            asset["preview_url"] = f"/api/admin/agent/proposals/{proposal_id}/images/{asset['sha256']}"
            self.document_images[asset["sha256"]] = asset

    def article_assets(self, candidate):
        body = " ".join((candidate.get(field) or "") for field in ("body_html", "thumbnail", "photo_base64"))
        assets = [deepcopy(asset) for asset in self.document_images.values() if asset["preview_url"] in body]
        # Only server-pinned URLs may be published through a document import.
        import re
        references = set(re.findall(r"/api/admin/agent/proposals/[a-zA-Z0-9-]+/images/[a-f0-9]{64}", body))
        if not references.issubset({asset["preview_url"] for asset in assets}):
            raise ValueError("Document image reference is unavailable. Reattach the source document.")
        return assets

    def _replace_operations(self, operations):
        if len(operations) > 30:
            raise ValueError("Review at most 30 changes in one proposal.")
        if len(json.dumps(operations, ensure_ascii=False).encode()) > 8 * 1024 * 1024:
            raise ValueError("Draft exceeds 8 MB. Split it into smaller reviews.")
        self.operations = operations

    async def read(self, resource: str, target: str = ""):
        if target:
            op = next(
                (o for o in self.operations if o["resource"] == resource and o["target"] == target),
                None,
            )
            if op:
                return deepcopy(op["after"])
        value = await self.store.read(resource, target)
        if not target and isinstance(value, list):
            items = {v["id"]: v for v in value}
            for op in self.operations:
                if op["resource"] == resource:
                    if op["after"] is None:
                        items.pop(op["target"], None)
                    else:
                        items[op["target"]] = deepcopy(op["after"])
            return list(items.values())
        return value

    async def stage(self, resource: str, target: str, candidate: dict | None, *, create=False):
        existing = next(
            (o for o in self.operations if o["resource"] == resource and o["target"] == target),
            None,
        )
        if resource == "media" and any(o["resource"] != "media" for o in self.operations):
            raise ValueError("Review an image upload separately before referencing it in content.")
        if resource != "media" and any(o["resource"] == "media" for o in self.operations):
            raise ValueError(
                "Approve the image upload first, then edit content using the uploaded URL."
            )
        before = (
            deepcopy(existing["before"]) if existing else await self.store.read(resource, target)
        )
        if (
            resource == "project"
            and any(o["resource"] == "project_order" for o in self.operations)
            and (before is None or before["project_type"] != candidate["project_type"])
        ):
            raise ValueError("Approve project creation/category changes before reordering.")
        if create and (before is not None or existing):
            raise ValueError("That ID already exists. Update it or choose a new ID.")
        if not create and before is None and not existing:
            raise ValueError("Target does not exist. Read the current records first.")
        op = {
            "resource": resource,
            "target": target,
            "before": before,
            "after": deepcopy(candidate),
        }
        if resource in {"project", "profile"} and candidate:
            assets = self.article_assets(candidate)
            if assets:
                op["assets"] = assets
        operations = [
            o for o in self.operations if (o["resource"], o["target"]) != (resource, target)
        ]
        if before != candidate:
            operations.append(op)
        if any(o.get("assets") for o in operations) and (len(operations) != 1 or operations[0]["resource"] not in {"project", "profile"}):
            raise ValueError("Review one project or profile with images separately from other actions.")
        self._replace_operations(operations)
        return {
            "status": "prepared",
            "message": "Awaiting explicit approval in the review wizard; no live data changed.",
            "operation": {k: deepcopy(v) for k, v in op.items() if k != "assets"},
        }

    def remove(self, resource: str, target: str):
        self.operations = [
            o for o in self.operations if (o["resource"], o["target"]) != (resource, target)
        ]
        return {"status": "removed_from_draft"}

    async def reorder(self, category: str, ids: list[str], include_archived: bool = False):
        projects = sorted(
            [p for p in await self.read("project") if p["project_type"] == category],
            key=lambda p: (p["display_order"], p["id"]),
        )
        visible = [p for p in projects if include_archived or not p["archive"]]
        if len(ids) != len(set(ids)) or set(ids) != {p["id"] for p in visible}:
            raise ValueError(
                "Supply every visible project ID in the category exactly once. Hidden archived positions are preserved."
            )
        by_id = {p["id"]: p for p in visible}
        iterator = iter(ids)
        ordered = [by_id[next(iterator)] if p in visible else p for p in projects]
        # Include every row, including unchanged archived rows, for stale-list detection.
        if any(
            o["resource"] == "project"
            and (o["before"] is None or o["before"]["project_type"] != o["after"]["project_type"])
            for o in self.operations
        ):
            raise ValueError("Approve project creation/category changes before reordering.")
        if any(o["resource"] == "media" or o.get("assets") for o in self.operations):
            raise ValueError("Approve the image/document review separately before reordering.")
        before = await self.store.read("project_order", category)
        existing = next(
            (
                o
                for o in self.operations
                if o["resource"] == "project_order" and o["target"] == category
            ),
            None,
        )
        operations = [
            o
            for o in self.operations
            if not (o["resource"] == "project_order" and o["target"] == category)
        ]
        operations.append(
            {
                "resource": "project_order",
                "target": category,
                "before": existing["before"] if existing else before,
                "after": {
                    "ids": [p["id"] for p in ordered],
                    "titles": [p["title"] for p in ordered],
                },
            }
        )
        self._replace_operations(operations)
        return {"status": "prepared", "order": self.operations[-1]["after"]}
