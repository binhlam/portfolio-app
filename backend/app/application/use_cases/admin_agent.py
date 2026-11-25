"""Bounded model orchestration over a preparation-only MCP gateway."""

import json
import logging
import time
from uuid import uuid4

from app.application.ports.admin_agent import AdminAgentModelPort
from app.application.ports.admin_workspace import AdminWorkspaceStore
from app.application.ports.chat import ModelUnavailable
from app.application.use_cases.admin_workspace import PreparationWorkspace

logger = logging.getLogger("admin.agent")

READ_TOOLS = frozenset({
    "read_admin_page", "get_project", "navigate_admin_page", "read_uploaded_media",
    "describe_admin_capabilities", "search_admin_resources", "read_analytics",
    "inspect_system_monitoring",
})
DELEGATE_TOOL = "delegate_task"
# Sub-agents get a narrower tool set than the orchestrator and can never delegate further.
SUBAGENT_TOOLS = {
    "researcher": READ_TOOLS - {"navigate_admin_page"},
    "content_editor": (READ_TOOLS - {"navigate_admin_page"}) | {
        "create_project", "update_project", "edit_project_body", "use_diagram_in_project", "prepare_project_thumbnail",
    },
}
DELEGATE_DEFINITION = {
    "name": DELEGATE_TOOL,
    "description": (
        "Hand a self-contained sub-task to a sub-agent with a narrower tool set and its own step budget. "
        "researcher: read-only lookups that resolve IDs and gather facts. "
        "content_editor: reads plus project article preparation in the same review draft. "
        "The sub-agent sees the attached source data but not this conversation, so write a complete brief. "
        "Returns the sub-agent's report."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "role": {"type": "string", "enum": sorted(SUBAGENT_TOOLS)},
            "task": {"type": "string", "minLength": 1, "maxLength": 4000},
        },
        "required": ["role", "task"],
        "additionalProperties": False,
    },
}


class AdminAgentExecutionError(Exception):
    def __init__(self, message, trace_id, proposal=None, code="agent_execution_error"):
        super().__init__(message)
        self.trace_id = trace_id
        self.proposal = proposal
        self.code = code


class AgentBudget:
    """Shared limits for one administrator request, across the orchestrator and its sub-agents."""

    def __init__(self, max_tokens, max_tool_errors, max_delegations):
        self.max_tokens = max_tokens
        self.max_tool_errors = max_tool_errors
        self.max_delegations = max_delegations
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cached_tokens = 0
        self.tool_errors = 0
        self.delegations = 0

    def spend(self, turn):
        self.prompt_tokens += turn.prompt_tokens
        self.completion_tokens += turn.completion_tokens
        self.cached_tokens += getattr(turn, "cached_tokens", 0) or 0
        if self.prompt_tokens + self.completion_tokens > self.max_tokens:
            raise ValueError(
                "The agent reached its token budget. Please split the request into smaller changes."
            )


class AdminAgentUseCase:
    def __init__(
        self,
        model: AdminAgentModelPort,
        store: AdminWorkspaceStore,
        gateway_factory,
        metrics=None,
        max_iterations=8,
        subagent_max_iterations=6,
        max_delegations=3,
        max_tool_errors=2,
        max_total_tokens=600_000,
    ):
        self.model = model
        self.store = store
        self.gateway_factory = gateway_factory
        self.metrics = metrics
        self.max_iterations = max_iterations
        self.subagent_max_iterations = subagent_max_iterations
        self.max_delegations = max_delegations
        self.max_tool_errors = max_tool_errors
        self.max_total_tokens = max_total_tokens

    async def _run_agent(self, command, gateway, tools, role, budget, steps, shared_context):
        """One bounded ReAct loop. Returns the final text, or None when the step limit is reached."""
        history = []
        allowed = {t["name"] for t in tools}
        limit = self.max_iterations if role is None else self.subagent_max_iterations
        agent = role or "orchestrator"
        for _ in range(limit):
            if role is None:
                turn = await self.model.react_step(command, history, tools)
            else:
                turn = await self.model.react_step(command, history, tools, role=role)
            budget.spend(turn)
            if not turn.calls:
                return turn.text or "Review the prepared result before approving."
            history.append(
                {
                    "role": "model",
                    "calls": [
                        {"id": c.id, "name": c.name, "arguments": c.arguments} for c in turn.calls
                    ],
                    "raw_state": turn.raw_state,
                }
            )
            for call in turn.calls:
                before = time.perf_counter()
                is_error = False
                if call.name not in allowed:
                    result, is_error = {"error": f"Tool {call.name} is not available to this agent."}, True
                elif call.name == DELEGATE_TOOL:
                    result = await self._delegate(call.arguments, gateway, budget, steps, shared_context)
                    is_error = result.get("status") == "rejected"
                else:
                    try:
                        result = await gateway.call(call.name, call.arguments)
                    except Exception as exc:
                        result, is_error = {"error": f"The tool call failed: {str(exc)[:500]}"}, True
                if is_error:
                    budget.tool_errors += 1
                    if self.metrics:
                        self.metrics.record_tool_call(
                            call.name if call.name in allowed else "unknown", "failure"
                        )
                    if budget.tool_errors > self.max_tool_errors:
                        # Repeated failures cancel this refinement, retaining the previously reviewed revision.
                        raise ValueError(
                            "An admin operation could not be prepared. Check the requested fields and try again."
                        )
                elif self.metrics:
                    self.metrics.record_tool_call(call.name, "success")
                history.append(
                    {
                        "role": "tool",
                        "name": call.name,
                        "call_id": call.id,
                        "result": result,
                        "is_error": is_error,
                    }
                )
                steps.append(
                    {
                        "tool": call.name,
                        "agent": agent,
                        "status": "failed"
                        if is_error
                        else "delegated"
                        if call.name == DELEGATE_TOOL
                        else "read"
                        if call.name in READ_TOOLS
                        else "prepared",
                        "duration_ms": int((time.perf_counter() - before) * 1000),
                    }
                )
        return None

    async def _delegate(self, arguments, gateway, budget, steps, shared_context):
        role = arguments.get("role")
        task = arguments.get("task")
        if role not in SUBAGENT_TOOLS or not isinstance(task, str) or not task.strip():
            return {"status": "rejected", "error": "Use role researcher or content_editor with a non-empty task."}
        if budget.delegations >= self.max_delegations:
            return {"status": "rejected", "error": "The delegation limit for this request is reached. Finish the work yourself."}
        budget.delegations += 1
        definitions = await gateway.discover()
        tools = [
            {"name": d.name, "description": d.description, "parameters": d.input_schema}
            for d in definitions
            if d.name in SUBAGENT_TOOLS[role]
        ]
        command = json.dumps({**shared_context, "brief": task[:4000]}, ensure_ascii=False)
        first_step = len(steps)
        report = await self._run_agent(command, gateway, tools, role, budget, steps, shared_context)
        used = [s["tool"] for s in steps[first_step:]]
        logger.info("admin_subagent role=%s tools=%d status=%s", role, len(used), "completed" if report else "step_limit")
        return {
            "role": role,
            "status": "completed" if report is not None else "step_limit",
            "report": report or "The sub-agent reached its step limit before finishing.",
            "tool_calls": used,
        }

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
        # Sub-agents see the same source data, but not the transcript or pending-change summary.
        shared_context = {k: v for k, v in context.items() if k not in {"conversation", "pending_changes"}}
        steps = []
        budget = AgentBudget(self.max_total_tokens, self.max_tool_errors, self.max_delegations)
        try:
            gateway = self.gateway_factory(workspace, attachment)
            definitions = await gateway.discover()
            tools = [
                {"name": d.name, "description": d.description, "parameters": d.input_schema}
                for d in definitions
            ] + [DELEGATE_DEFINITION]
            final = await self._run_agent(command, gateway, tools, None, budget, steps, shared_context)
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
                "admin_prepare request_id=%s proposal=%s revision=%s tools=%d delegations=%d "
                "prompt_tokens=%d cached_tokens=%d completion_tokens=%d status=success",
                request_id,
                reviewed["id"],
                reviewed["revision"],
                len(steps),
                budget.delegations,
                budget.prompt_tokens,
                budget.cached_tokens,
                budget.completion_tokens,
            )
            if self.metrics:
                self.metrics.record_command("success")
                self.metrics.record_tokens(budget.prompt_tokens, budget.completion_tokens, budget.cached_tokens)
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
