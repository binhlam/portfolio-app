"""PostgreSQL approval boundary shared by all API workers.

Short transactions claim refinement/approval. The model never holds a transaction
or receives an execution tool. All target snapshots are checked before any write.
"""

import hashlib
import json
import time
from copy import deepcopy
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.adapters.outbound.persistence.models import (
    AboutProfile,
    AdminConversationRecord,
    AdminDashboardRecord,
    AdminEffectRecord,
    AdminProposalRecord,
    ProjectRecord,
)
from app.application.ports.admin_workspace import ProposalConflict, ProposalNotFound

MODELS = {"project": ProjectRecord, "profile": AboutProfile, "dashboard": AdminDashboardRecord}
EXTERNAL = {"media", "notification"}


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def snapshot(row):
    return {c.name: deepcopy(getattr(row, c.name)) for c in row.__table__.columns} if row else None


async def lock_content(session):
    # Serializes short content writes, including category membership and ordering.
    await session.execute(text("SELECT pg_advisory_xact_lock(18102026)"))


def proposal_view(row):
    return {
        key: deepcopy(getattr(row, key))
        for key in (
            "id",
            "conversation_id",
            "revision",
            "status",
            "operations",
            "digest",
            "expires_at",
            "result",
        )
    }


def refresh_digest(row):
    row.digest = digest({"id": row.id, "revision": row.revision, "operations": row.operations})


class PostgresAdminWorkspaceStore:
    def __init__(self, sessions, monitoring=None):
        self.sessions = sessions
        self.monitoring = monitoring or {}

    async def _read(self, session, resource, target=""):
        if resource in EXTERNAL:
            return None
        if resource == "project_order":
            rows = (
                await session.scalars(
                    select(ProjectRecord)
                    .where(ProjectRecord.project_type == target)
                    .order_by(ProjectRecord.display_order, ProjectRecord.id)
                )
            ).all()
            return {"ids": [r.id for r in rows], "revisions": {r.id: r.revision for r in rows}}
        model = MODELS.get(resource)
        if model is None:
            raise ValueError("Unknown admin resource")
        if target:
            return snapshot(await session.get(model, target))
        return [snapshot(r) for r in await session.scalars(select(model).order_by(model.id))]

    async def read(self, resource, target=""):
        if resource == "statistics":
            from app.adapters.outbound.persistence.analytics import read_statistics

            return await read_statistics(self.sessions, target or None)
        if resource == "system_status":
            try:
                async with self.sessions() as session:
                    await session.execute(text("SELECT 1"))
                database = "connected"
            except Exception:
                database = "unavailable"
            return {
                "database": database, "configuration": deepcopy(self.monitoring),
                "grafana_api": "not_connected",
                "external_provider_health": "not_probed",
                "note": "Configuration flags do not verify provider credentials, S3 permissions, Claude API quota or Grafana availability.",
            }
        if resource == "monitoring":
            return deepcopy(self.monitoring)
        if resource == "diagrams":
            from app.config import BACKEND_ROOT

            manifests = sorted((BACKEND_ROOT / "data/diagrams").rglob("manifest.json"))
            return {
                "library_url": "/diagrams/index.html",
                "catalogs": [
                    {
                        "path": str(path.relative_to(BACKEND_ROOT / "data/diagrams")),
                        "items": json.loads(path.read_text()),
                    }
                    for path in manifests
                ],
            }
        async with self.sessions() as session:
            return await self._read(session, resource, target)

    async def _owned(self, session, owner, proposal_id, lock=False):
        row = await session.get(AdminProposalRecord, proposal_id, with_for_update=lock)
        if row is None or row.owner != owner:
            raise ProposalNotFound("Proposal not found")
        return row

    async def get(self, owner, proposal_id):
        async with self.sessions() as session:
            row = await self._owned(session, owner, proposal_id)
            result = proposal_view(row)
            conv = await session.get(AdminConversationRecord, row.conversation_id)
            result["messages"] = conv.messages
            result["effects"] = [
                {
                    "id": e.id,
                    "resource": e.resource,
                    "status": "unknown"
                    if e.status == "running" and e.started_at + 180 <= time.time()
                    else e.status,
                    "result": e.result,
                }
                for e in await session.scalars(
                    select(AdminEffectRecord).where(AdminEffectRecord.proposal_id == row.id)
                )
            ]
            if row.status in {"pending", "idle"} and row.expires_at <= time.time():
                result["status"] = "expired"
            if row.status == "refining" and row.lease_until <= time.time():
                result["status"] = "interrupted"
            return result

    async def conversation(self, owner, conversation_id):
        async with self.sessions() as session:
            conv = await session.get(AdminConversationRecord, conversation_id)
            if not conv or conv.owner != owner or not conv.active_proposal_id:
                raise ProposalNotFound("Conversation not found")
            proposal_id = conv.active_proposal_id
        return await self.get(owner, proposal_id)

    async def begin(self, owner, conversation_id, proposal_id, revision):
        try:
            async with self.sessions() as session, session.begin():
                # Prevent concurrent first messages from creating two active proposals.
                await session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:conversation))"),
                    {"conversation": conversation_id},
                )
                conv = await session.get(
                    AdminConversationRecord, conversation_id, with_for_update=True
                )
                if conv is None:
                    conv = AdminConversationRecord(id=conversation_id, owner=owner, messages=[])
                    session.add(conv)
                if conv.owner != owner:
                    raise ProposalNotFound("Conversation not found")
                if proposal_id:
                    row = await self._owned(session, owner, proposal_id, True)
                    if row.conversation_id != conversation_id or conv.active_proposal_id != row.id:
                        raise ProposalConflict("This is not the active draft.")
                    if revision != row.revision:
                        raise ProposalConflict("Draft changed. Reload the latest revision.")
                    if row.status not in {"pending", "idle", "refining"}:
                        raise ProposalConflict("Start a new draft after a completed decision.")
                    if row.expires_at <= time.time():
                        raise ProposalConflict(
                            "Draft expired. Start a new draft from current data."
                        )
                    if row.status == "refining" and row.lease_until > time.time():
                        raise ProposalConflict("A draft revision is already in progress.")
                else:
                    if conv.active_proposal_id:
                        active = await session.get(AdminProposalRecord, conv.active_proposal_id)
                        if (
                            active
                            and active.status in {"pending", "idle", "refining", "applying"}
                            and active.expires_at > time.time()
                        ):
                            raise ProposalConflict(
                                "Continue the active draft instead of creating a duplicate."
                            )
                    row = AdminProposalRecord(
                        id=str(uuid4()),
                        owner=owner,
                        conversation_id=conversation_id,
                        revision=1,
                        status="idle",
                        operations=[],
                        digest="",
                        expires_at=int(time.time()) + 86400,
                        lease_id="",
                        lease_until=0,
                        idempotency_key="",
                        result={},
                    )
                    session.add(row)
                    conv.active_proposal_id = row.id
                row.status = "refining"
                row.lease_id = str(uuid4())
                row.lease_until = int(time.time()) + 180
                await session.flush()
                view = proposal_view(row)
                view["lease_id"] = row.lease_id
                view["messages"] = deepcopy(conv.messages)
                # Receipts are trusted provider results, scoped to this owner AND conversation.
                uploads = await session.scalars(
                    select(AdminEffectRecord)
                    .join(AdminProposalRecord, AdminEffectRecord.proposal_id == AdminProposalRecord.id)
                    .where(
                        AdminProposalRecord.owner == owner,
                        AdminProposalRecord.conversation_id == conversation_id,
                        AdminEffectRecord.resource == "media",
                        AdminEffectRecord.status == "uploaded",
                    )
                    .order_by(AdminProposalRecord.expires_at.desc(), AdminEffectRecord.id)
                    .limit(10)
                )
                view["uploaded_media"] = [
                    {"filename": effect.payload.get("filename", "image"), "url": effect.result["url"]}
                    for effect in uploads if effect.result.get("url")
                ]
                return view
        except IntegrityError as exc:
            raise ProposalConflict("Conversation changed. Reload and retry.") from exc

    async def finish(self, owner, proposal, operations, messages, error=False):
        async with self.sessions() as session, session.begin():
            conv = await session.get(
                AdminConversationRecord, proposal["conversation_id"], with_for_update=True
            )
            row = await self._owned(session, owner, proposal["id"], True)
            if row.status != "refining" or row.lease_id != proposal["lease_id"]:
                raise ProposalConflict("A newer draft revision has replaced this response.")
            if not error:
                row.operations = deepcopy(operations)
            row.revision += 1
            row.status = "pending" if row.operations else "idle"
            row.lease_id = ""
            row.lease_until = 0
            refresh_digest(row)
            conv.messages = deepcopy(messages[-40:])
            return proposal_view(row)

    async def decide(self, owner, proposal_id, revision, digest, approve, idempotency_key):
        try:
            async with self.sessions() as session, session.begin():
                row = await self._owned(session, owner, proposal_id, True)
                if row.revision != revision or row.digest != digest:
                    raise ProposalConflict("This review is outdated. Reload the latest draft.")
                terminal = "applied" if approve else "rejected"
                if approve and row.status in {"applying", "apply_failed"}:
                    if row.idempotency_key == idempotency_key:
                        return proposal_view(row)
                    raise ProposalConflict("This document review has already been approved.")
                if row.status == terminal:
                    if row.idempotency_key == idempotency_key:
                        return proposal_view(row)
                    raise ProposalConflict("This draft has already been decided.")
                if row.status != "pending":
                    raise ProposalConflict("Only a completed, pending draft can be decided.")
                if row.expires_at <= time.time():
                    raise ProposalConflict("Draft expired. Generate a new draft.")
                if approve:
                    await lock_content(session)
                    for op in row.operations:
                        current = await self._read(session, op["resource"], op["target"])
                        if current != op["before"]:
                            raise ProposalConflict(
                                "Live data changed for "
                                + op["target"]
                                + ". Reject and regenerate from current data."
                            )
                    if any(op.get("assets") for op in row.operations):
                        if len(row.operations) != 1 or row.operations[0]["resource"] not in {"project", "profile"}:
                            raise ProposalConflict("Review one project or profile with images at a time.")
                        effect_id = str(uuid4())
                        session.add(AdminEffectRecord(id=effect_id, proposal_id=row.id, resource="document_post" if row.operations[0]["resource"] == "project" else "profile_photo", payload={"operation": deepcopy(row.operations[0])}, status="queued", result={}))
                        row.status = "applying"
                        row.idempotency_key = idempotency_key
                        row.result = {"changed": [], "effect_ids": [effect_id]}
                        return proposal_view(row)
                    effects = []
                    changed = []
                    for op in row.operations:
                        resource, target, after = op["resource"], op["target"], op["after"]
                        if resource in EXTERNAL:
                            effect_id = str(uuid4())
                            effects.append(effect_id)
                            session.add(
                                AdminEffectRecord(
                                    id=effect_id,
                                    proposal_id=row.id,
                                    resource=resource,
                                    payload=after,
                                    status="queued",
                                    result={},
                                )
                            )
                        elif resource == "project_order":
                            for index, project_id in enumerate(after["ids"]):
                                record = await session.get(ProjectRecord, project_id)
                                record.display_order = index
                                record.revision += 1
                        else:
                            model = MODELS[resource]
                            record = await session.get(model, target)
                            if after is None:
                                if resource != "dashboard":
                                    raise ValueError("Deletion is only supported for dashboards.")
                                await session.delete(record)
                            else:
                                new = record is None
                                if new:
                                    record = model(id=target)
                                    session.add(record)
                                for key, value in after.items():
                                    if key not in {"id", "revision", "display_order"}:
                                        setattr(record, key, value)
                                record.revision = 1 if new else record.revision + 1
                                if resource == "project" and (
                                    new or op["before"]["project_type"] != after["project_type"]
                                ):
                                    from sqlalchemy import func

                                    last = await session.scalar(
                                        select(func.max(ProjectRecord.display_order)).where(
                                            ProjectRecord.project_type == after["project_type"]
                                        )
                                    )
                                    record.display_order = (last if last is not None else -1) + 1
                        changed.append({"resource": resource, "target": target})
                    row.result = {"changed": changed, "effect_ids": effects}
                else:
                    row.result = {"changed": [], "effect_ids": []}
                row.status = terminal
                row.idempotency_key = idempotency_key
                return proposal_view(row)
        except IntegrityError as exc:
            raise ProposalConflict(
                "A target already exists or changed. Regenerate the draft."
            ) from exc


    async def complete_document_effect(self, effect_id, resolved, receipts):
        """Recheck the reviewed snapshot after uploads, then commit the article once."""
        async with self.sessions() as session, session.begin():
            effect = await session.get(AdminEffectRecord, effect_id, with_for_update=True)
            row = await session.get(AdminProposalRecord, effect.proposal_id, with_for_update=True)
            if row.status == "applied" and effect.status == "uploaded":
                return
            if row.status not in {"applying", "apply_failed"} or not row.idempotency_key:
                raise ProposalConflict("Document approval is no longer active.")
            op = effect.payload["operation"]
            await lock_content(session)
            resource = op["resource"]
            current = await self._read(session, resource, op["target"])
            if current != op["before"]:
                raise ProposalConflict("Live content changed during image upload. Nothing was saved; prepare a fresh review.")
            record = await session.get(MODELS[resource], op["target"])
            new = record is None
            if new:
                record = MODELS[resource](id=op["target"])
                session.add(record)
            for key, value in resolved.items():
                if key not in {"id", "revision", "display_order"}:
                    setattr(record, key, value)
            record.revision = 1 if new else record.revision + 1
            if resource == "project" and (new or op["before"]["project_type"] != resolved["project_type"]):
                from sqlalchemy import func
                last = await session.scalar(select(func.max(ProjectRecord.display_order)).where(ProjectRecord.project_type == resolved["project_type"]))
                record.display_order = (last if last is not None else -1) + 1
            effect.status = "uploaded"
            effect.result = {"assets": receipts, "message": "All approved images uploaded. Content saved with resolved image URLs."}
            row.status = "applied"
            row.result = {"changed": [{"resource": resource, "target": op["target"]}], "effect_ids": [effect.id]}

    async def fail_document_effect(self, effect_id, status, message):
        async with self.sessions() as session, session.begin():
            effect = await session.get(AdminEffectRecord, effect_id, with_for_update=True)
            row = await session.get(AdminProposalRecord, effect.proposal_id, with_for_update=True)
            if row.status == "applied":
                return
            effect.status = status
            effect.result = {**effect.result, "message": message}
            row.status = "apply_failed"
