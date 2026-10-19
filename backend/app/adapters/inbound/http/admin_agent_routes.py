import base64
import hashlib
import io
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from PIL import Image
from pydantic import Field, ValidationError

from app.adapters.inbound.http.admin_schemas import ChatInput, DecisionInput, StrictModel
from app.adapters.inbound.http.admin_session import require_admin_session
from app.adapters.inbound.http.transient_uploads import read_transient_upload
from app.application.ports.admin_workspace import ProposalConflict, ProposalNotFound
from app.application.ports.document_parser import DocumentImportLimitError
from app.application.use_cases.admin_agent import AdminAgentExecutionError

MAX_UPLOAD = 8 * 1024 * 1024


def image_attachment(raw, filename):
    if len(raw) > 5 * 1024 * 1024:
        raise ValueError("Images must be at most 5 MB")
    with Image.open(io.BytesIO(raw)) as image:
        if image.format not in {"PNG", "JPEG", "WEBP"} or image.width * image.height > 20000000:
            raise ValueError("Use a PNG, JPEG or WebP image up to 20 megapixels")
        fmt = image.format
        image.verify()
    ext = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[fmt]
    sha = hashlib.sha256(raw).hexdigest()
    return {
        "filename": Path(filename).name,
        "storage_filename": sha + "." + ext,
        "sha256": sha,
        "mime_type": "image/" + ("jpeg" if ext == "jpg" else ext),
        "data_base64": base64.b64encode(raw).decode(),
    }


class DraftEditInput(StrictModel):
    revision: int = Field(ge=1)
    conversation_id: str = Field(min_length=16, max_length=100)
    resource: Literal["project", "profile", "dashboard"]
    target: str = Field(min_length=1, max_length=100)
    changes: dict


def create_admin_agent_router(admin_agent_use_case, store, dispatcher, document_parser=None):
    router = APIRouter(prefix="/api/admin/agent")

    async def run(request, body, document=None, attachment=None):
        owner = await require_admin_session(request)
        try:
            return await admin_agent_use_case.execute(
                user_command=body.command,
                user_email=owner,
                conversation_id=body.conversation_id,
                proposal_id=body.proposal_id,
                revision=body.revision,
                page=body.page,
                attached_document=document,
                attachment=attachment,
            )
        except TimeoutError as exc:
            raise HTTPException(
                504,
                detail={
                    "code": "preparation_timeout",
                    "message": "Preparation timed out. Refresh draft status before retrying.",
                },
            ) from exc
        except AdminAgentExecutionError as exc:
            raise HTTPException(
                503,
                detail={
                    "code": exc.code,
                    "message": str(exc),
                    "trace_id": exc.trace_id,
                    "proposal": exc.proposal,
                },
            ) from exc
        except ProposalConflict as exc:
            raise HTTPException(
                409, detail={"code": "proposal_conflict", "message": str(exc)}
            ) from exc
        except ProposalNotFound as exc:
            raise HTTPException(404, "Proposal not found") from exc

    @router.post("/chat")
    async def chat(request: Request, body: ChatInput):
        return await run(request, body)

    @router.post("/chat-upload")
    async def chat_upload(
        request: Request, payload: Annotated[str, Form()], file: UploadFile = File(...)
    ):
        await require_admin_session(request)
        try:
            body = ChatInput.model_validate_json(payload)
        except ValidationError as exc:
            raise HTTPException(422, "Invalid chat payload") from exc
        raw = await read_transient_upload(file, MAX_UPLOAD)
        document = None
        attachment = None
        try:
            if (file.content_type or "").startswith("image/"):
                from starlette.concurrency import run_in_threadpool

                attachment = await run_in_threadpool(
                    image_attachment, raw, file.filename or "image"
                )
            elif document_parser:
                document = await document_parser.parse_document(
                    raw, Path(file.filename or "document").name, file.content_type
                )
            else:
                raise ValueError("Document parsing unavailable")
        except DocumentImportLimitError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                422,
                "Attachment could not be read. Use a supported, unencrypted document or PNG/JPEG/WebP image.",
            ) from exc
        return await run(request, body, document, attachment)

    @router.get("/conversations/{conversation_id}")
    async def conversation(request: Request, conversation_id: str):
        owner = await require_admin_session(request)
        try:
            return await store.conversation(owner, conversation_id)
        except ProposalNotFound as exc:
            raise HTTPException(404, "Conversation not found") from exc

    @router.post("/proposals/{proposal_id}/complete-effects")
    async def complete_effects(request: Request, proposal_id: str):
        owner = await require_admin_session(request)
        try:
            proposal = await store.get(owner, proposal_id)
        except ProposalNotFound as exc:
            raise HTTPException(404, "Proposal not found") from exc
        if proposal["status"] not in {"applied", "applying", "apply_failed"}:
            raise HTTPException(409, "Proposal must already be approved")
        await dispatcher.dispatch(proposal_id, retry_documents=True)
        return await store.get(owner, proposal_id)

    @router.get("/proposals/{proposal_id}/images/{image_id}")
    async def preview_document_image(request: Request, proposal_id: str, image_id: str):
        owner = await require_admin_session(request)
        try:
            proposal = await store.get(owner, proposal_id)
        except ProposalNotFound as exc:
            raise HTTPException(404, "Image not found") from exc
        for operation in proposal["operations"]:
            for asset in operation.get("assets", []):
                if asset["sha256"] == image_id:
                    return Response(base64.b64decode(asset["data_base64"], validate=True), media_type=asset["mime_type"], headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
        raise HTTPException(404, "Image not found")

    @router.get("/proposals/{proposal_id}")
    async def proposal(request: Request, proposal_id: str):
        owner = await require_admin_session(request)
        try:
            return await store.get(owner, proposal_id)
        except ProposalNotFound as exc:
            raise HTTPException(404, "Proposal not found") from exc

    @router.patch("/proposals/{proposal_id}")
    async def edit_draft(request: Request, proposal_id: str, body: DraftEditInput):
        owner = await require_admin_session(request)
        try:
            return await admin_agent_use_case.revise(
                owner,
                proposal_id,
                body.conversation_id,
                body.revision,
                body.resource,
                body.target,
                body.changes,
            )
        except AdminAgentExecutionError as exc:
            raise HTTPException(
                422,
                detail={"message": str(exc), "proposal": exc.proposal, "trace_id": exc.trace_id},
            ) from exc
        except ProposalConflict as exc:
            raise HTTPException(409, detail={"message": str(exc)}) from exc
        except ProposalNotFound as exc:
            raise HTTPException(404, "Proposal not found") from exc

    async def decision(request, proposal_id, body, approve):
        owner = await require_admin_session(request)
        try:
            await store.decide(
                owner, proposal_id, body.revision, body.digest, approve, body.idempotency_key
            )
            if approve:
                await dispatcher.dispatch(proposal_id)
            return await store.get(owner, proposal_id)
        except ProposalNotFound as exc:
            raise HTTPException(404, "Proposal not found") from exc
        except ProposalConflict as exc:
            raise HTTPException(
                409, detail={"code": "proposal_conflict", "message": str(exc)}
            ) from exc

    @router.post("/proposals/{proposal_id}/approve")
    async def approve(request: Request, proposal_id: str, body: DecisionInput):
        return await decision(request, proposal_id, body, True)

    @router.post("/proposals/{proposal_id}/reject")
    async def reject(request: Request, proposal_id: str, body: DecisionInput):
        return await decision(request, proposal_id, body, False)

    @router.post("/approve-draft", status_code=410)
    async def retired(request: Request):
        await require_admin_session(request)
        return {"detail": "Direct publication is retired. Review and approve a versioned proposal."}

    return router
