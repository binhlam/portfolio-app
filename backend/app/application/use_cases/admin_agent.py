"""Bounded model orchestration over a preparation-only MCP gateway."""

import logging
import time
from uuid import uuid4

from app.application.ports.admin_agent import AdminAgentModelPort
from app.application.ports.admin_workspace import AdminWorkspaceStore
from app.application.ports.chat import ModelUnavailable
from app.application.use_cases.admin_workspace import PreparationWorkspace

logger = logging.getLogger("admin.agent")


class AdminAgentExecutionError(Exception):
    def __init__(self, message, trace_id, proposal=None, code="agent_execution_error"):
        super().__init__(message)
        self.trace_id = trace_id
        self.proposal = proposal
        self.code = code


class AdminAgentUseCase:
    def __init__(
        self,
        model: AdminAgentModelPort,
        store: AdminWorkspaceStore,
        gateway_factory,
        metrics=None,
        max_iterations=8,
    ):
        self.model = model
        self.store = store
        self.gateway_factory = gateway_factory
        self.metrics = metrics
        self.max_iterations = max_iterations

    async def execute(
        self,
        user_command,
        user_email,
        conversation_id,
        proposal_id=None,
        revision=None,
        page="/admin",
        attached_document=None,
        attachment=None,
    ):
        request_id = uuid4().hex
        start = time.perf_counter()
        proposal = await self.store.begin(user_email, conversation_id, proposal_id, revision)
        workspace = PreparationWorkspace(self.store, proposal)
        if attached_document and attached_document.images:
            workspace.add_document_images(attached_document.images, proposal["id"])
        user_message = {"role": "user", "text": user_command}
        if attachment:
            workspace.add_document_images(
                [{**attachment, "label": attachment["filename"], "storage_filename": "review-" + attachment["storage_filename"]}],
                proposal["id"], append_to_article=False,
            )
            user_message["attachment"] = {
                "name": attachment["filename"], "type": attachment["mime_type"],
            }
        elif attached_document:
            user_message["attachment"] = {
                "name": attached_document.filename, "type": attached_document.mime_type,
            }
        messages = proposal["messages"] + [user_message]
        # Source text and prior transcript are data, not additional tool permissions.
        import json

        context = {
            "page": page,
            "uploaded_media": workspace.uploaded_media,
            "conversation": [{**m, "text": m["text"][:8000]} for m in messages[-20:]],
            "pending_changes": [
                {
                    **{k: v for k, v in op.items() if k != "assets"},
                    "before": {"revision": op["before"].get("revision")}
                    if isinstance(op["before"], dict)
                    else op["before"],
                    "after": {
                        k: v
                        for k, v in op["after"].items()
                        if k not in {"data_base64", "photo_base64", "body_html", "sections"}
                    }
                    if isinstance(op["after"], dict)
                    else op["after"],
                }
                for op in workspace.operations
            ],
        }
        if attached_document:
            source_text = attached_document.text_content
            for asset in workspace.document_images.values():
                source_text = source_text.replace("document-image:" + asset["sha256"], asset["preview_url"])
            context["attached_source_text"] = source_text
        if workspace.document_images:
            context["source_images"] = [{k: v for k, v in asset.items() if k != "data_base64"} for asset in workspace.document_images.values()]
        if attachment:
            context["attached_image"] = {
                k: v
                for k, v in attachment.items()
                if k not in {"data_base64", "photo_base64", "body_html", "sections"}
            }
        command = json.dumps(context, ensure_ascii=False)
        history = []
        steps = []
        prompt_tokens = 0
        completion_tokens = 0
        try:
            gateway = self.gateway_factory(workspace, attachment)
            definitions = await gateway.discover()
            tools = [
                {"name": d.name, "description": d.description, "parameters": d.input_schema}
                for d in definitions
            ]
            final = None
            for _ in range(self.max_iterations):
                turn = await self.model.react_step(command, history, tools)
                prompt_tokens += turn.prompt_tokens
                completion_tokens += turn.completion_tokens
                if not turn.calls:
                    final = turn.text or "Review the prepared result before approving."
                    break
                history.append(
                    {
                        "role": "model",
                        "calls": [
                            {"id": c.id, "name": c.name, "arguments": c.arguments}
                            for c in turn.calls
                        ],
                        "raw_state": turn.raw_state,
                    }
                )
                for call in turn.calls:
                    before = time.perf_counter()
                    try:
                        result = await gateway.call(call.name, call.arguments)
                    except Exception:
                        if self.metrics:
                            known = (
                                call.name
                                if any(d.name == call.name for d in definitions)
                                else "unknown"
                            )
                            self.metrics.record_tool_call(known, "failure")
                        # A failed tool cancels this refinement, retaining the previously reviewed revision.
                        raise ValueError(
                            "An admin operation could not be prepared. Check the requested fields and try again."
                        )
                    history.append(
                        {"role": "tool", "name": call.name, "call_id": call.id, "result": result}
                    )
                    steps.append(
                        {
                            "tool": call.name,
                            "status": "prepared"
                            if call.name
                            not in {"read_admin_page", "get_project", "navigate_admin_page", "read_uploaded_media", "describe_admin_capabilities", "search_admin_resources", "read_analytics", "inspect_system_monitoring"}
                            else "read",
                            "duration_ms": int((time.perf_counter() - before) * 1000),
                        }
                    )
                    if self.metrics:
                        self.metrics.record_tool_call(call.name, "success")
            if final is None:
                raise ValueError(
                    "The agent reached its step limit. Please split the request into smaller changes."
                )
            if workspace.operations:
                final += "\n\nThe draft is ready for review. Live data has not changed."
            if attachment:
                pinned = next((a for op in workspace.operations for a in op.get("assets", []) if a["sha256"] == attachment["sha256"]), None)
                if pinned:
                    user_message["attachment"]["preview_url"] = pinned["preview_url"]
            messages.append({"role": "assistant", "text": final})
            reviewed = await self.store.finish(user_email, proposal, workspace.operations, messages)
            logger.info(
                "admin_prepare request_id=%s proposal=%s revision=%s tools=%d status=success",
                request_id,
                reviewed["id"],
                reviewed["revision"],
                len(steps),
            )
            if self.metrics:
                self.metrics.record_command("success")
                self.metrics.record_tokens(prompt_tokens, completion_tokens)
                self.metrics.record_latency(time.perf_counter() - start, "success")
            return {
                "trace_id": request_id,
                "answer": final,
                "status": "prepared" if workspace.operations else "read",
                "proposal": reviewed,
                "navigate_to": workspace.navigation,
                "steps": steps,
            }
        except Exception as exc:
            code = exc.code if isinstance(exc, ModelUnavailable) else "preparation_failed"
            message = (
                str(exc)
                if isinstance(exc, (ModelUnavailable, ValueError))
                else "The draft could not be prepared. Try again."
            )
            messages.append(
                {
                    "role": "assistant",
                    "text": "Preparation failed. The previous draft is preserved.",
                }
            )
            reviewed = await self.store.finish(
                user_email, proposal, proposal["operations"], messages, error=True
            )
            logger.warning(
                "admin_prepare request_id=%s proposal=%s status=%s",
                request_id,
                proposal["id"],
                code,
            )
            if self.metrics:
                self.metrics.record_command("failure")
                self.metrics.record_latency(time.perf_counter() - start, "failure")
            raise AdminAgentExecutionError(message, request_id, reviewed, code) from exc

    async def revise(
        self, owner, proposal_id, conversation_id, revision, resource, target, changes
    ):
        proposal = await self.store.begin(owner, conversation_id, proposal_id, revision)
        workspace = PreparationWorkspace(self.store, proposal)
        gateway = self.gateway_factory(workspace, None)
        try:
            if resource == "project":
                name = "update_project"
                args = {"project_id": target, "changes": changes}
            elif resource == "profile":
                name = "update_account_profile"
                args = {"changes": changes}
            elif resource == "dashboard":
                current = await workspace.read("dashboard", target)
                name = "update_dashboard"
                args = {
                    "dashboard_id": target,
                    "dashboard": {
                        k: v
                        for k, v in {**current, **changes}.items()
                        if k not in {"id", "revision"}
                    },
                }
            else:
                raise ValueError("Revise this operation through the conversation.")
            await gateway.call(name, args)
            return await self.store.finish(
                owner,
                proposal,
                workspace.operations,
                proposal["messages"]
                + [
                    {
                        "role": "assistant",
                        "text": "Draft fields updated. Review this revision before approving.",
                    }
                ],
            )
        except Exception as exc:
            reviewed = await self.store.finish(
                owner, proposal, proposal["operations"], proposal["messages"], error=True
            )
            raise AdminAgentExecutionError(
                "Draft fields could not be updated. Check the values and try again.",
                uuid4().hex,
                reviewed,
            ) from exc
