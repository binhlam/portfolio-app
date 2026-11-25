"""Fixture-based tests for the Admin Agent loop: sub-agent delegation, tool-error recovery and budgets.

No model provider or database is used: a scripted model plays each agent role.
"""

from uuid import uuid4

import pytest

from app.application.ports.admin_agent import AdminAgentModelTurn, AdminAgentToolCall
from app.application.ports.chat import ToolDefinition
from app.application.use_cases.admin_agent import (
    DELEGATE_TOOL,
    SUBAGENT_TOOLS,
    AdminAgentExecutionError,
    AdminAgentUseCase,
)

TOOLS = ["get_project", "search_admin_resources", "update_project", "send_admin_alert", "navigate_admin_page"]


def call(name, **arguments):
    return AdminAgentToolCall(uuid4().hex, name, arguments)


def turn(*calls, text="", tokens=10):
    return AdminAgentModelTurn("", tuple(calls), text, prompt_tokens=tokens, completion_tokens=tokens)


class Store:
    async def begin(self, owner, conversation_id, proposal_id, revision):
        return {"id": "p1", "revision": 1, "conversation_id": conversation_id, "messages": [], "operations": []}

    async def finish(self, owner, proposal, operations, messages, error=False):
        return {**proposal, "operations": operations, "messages": messages, "error": error}


class Gateway:
    def __init__(self, workspace, failures=0):
        self.workspace, self.failures, self.calls = workspace, failures, []

    async def discover(self):
        return [ToolDefinition(name, f"{name} tool", {"type": "object"}) for name in TOOLS]

    async def call(self, name, arguments):
        self.calls.append(name)
        if self.failures:
            self.failures -= 1
            raise ValueError("title: field required")
        if name == "update_project":
            self.workspace.operations.append(
                {"resource": "project", "target": "alpha", "before": {"revision": 1}, "after": arguments}
            )
            return {"status": "prepared"}
        return {"id": "alpha", "title": "Alpha"}


class Model:
    """Plays scripted turns per role and records what each agent was given."""

    def __init__(self, script):
        self.script = {role: list(turns) for role, turns in script.items()}
        self.seen = []

    async def react_step(self, command, history, tools, role=None):
        self.seen.append({"role": role, "command": command, "tools": [t["name"] for t in tools], "history": list(history)})
        turns = self.script.get(role) or []
        return turns.pop(0) if turns else turn(text=f"{role or 'orchestrator'} done")


def use_case(model, failures=0, **limits):
    gateways = []

    def factory(workspace, attachment):
        gateway = Gateway(workspace, failures)
        gateways.append(gateway)
        return gateway

    return AdminAgentUseCase(model, Store(), factory, **limits), gateways


async def run(case, command="Rewrite the Alpha article summary"):
    return await case.execute(command, "admin@example.test", str(uuid4()))


async def test_orchestrator_delegates_to_content_editor_in_the_same_draft():
    model = Model({
        None: [turn(call(DELEGATE_TOOL, role="content_editor", task="Shorten the summary of project alpha."))],
        "content_editor": [
            turn(call("get_project", project_id="alpha")),
            turn(call("update_project", project_id="alpha", changes={"summary": "Short"})),
            turn(text="Prepared a shorter summary for alpha."),
        ],
    })
    case, gateways = use_case(model)
    result = await run(case)

    assert result["status"] == "prepared"
    assert result["proposal"]["operations"][0]["after"]["changes"] == {"summary": "Short"}
    editor = [s for s in model.seen if s["role"] == "content_editor"]
    # The sub-agent gets its allowlist only, cannot delegate and receives the brief, not the transcript.
    assert set(editor[0]["tools"]) == set(TOOLS) & SUBAGENT_TOOLS["content_editor"]
    assert DELEGATE_TOOL not in editor[0]["tools"]
    assert "Shorten the summary" in editor[0]["command"] and "conversation" not in editor[0]["command"]
    report = model.seen[-1]["history"][-1]
    assert report["name"] == DELEGATE_TOOL and report["result"]["status"] == "completed"
    assert report["result"]["tool_calls"] == ["get_project", "update_project"]
    assert [(s["agent"], s["tool"], s["status"]) for s in result["steps"]] == [
        ("content_editor", "get_project", "read"),
        ("content_editor", "update_project", "prepared"),
        ("orchestrator", DELEGATE_TOOL, "delegated"),
    ]


async def test_orchestrator_sees_delegate_tool_but_subagent_tools_are_restricted():
    model = Model({
        None: [turn(call(DELEGATE_TOOL, role="researcher", task="Find alpha"))],
        "researcher": [turn(call("update_project", project_id="alpha", changes={})), turn(text="Could not edit.")],
    })
    case, gateways = use_case(model)
    result = await run(case)
    assert DELEGATE_TOOL in model.seen[0]["tools"]
    assert "update_project" not in gateways[0].calls
    assert result["status"] == "read" and result["proposal"]["operations"] == []
    refused = [s for s in result["steps"] if s["agent"] == "researcher"][0]
    assert refused["status"] == "failed"


async def test_delegation_limit_is_reported_back_to_orchestrator():
    brief = call(DELEGATE_TOOL, role="researcher", task="Find alpha")
    model = Model({None: [turn(brief), turn(call(DELEGATE_TOOL, role="researcher", task="Again"))]})
    case, _ = use_case(model, max_delegations=1)
    await run(case)
    second = model.seen[-1]["history"][-1]["result"]
    assert second["status"] == "rejected" and "limit" in second["error"]


async def test_subagent_step_limit_returns_partial_status_instead_of_failing():
    looping = [turn(call("get_project", project_id="alpha")) for _ in range(3)]
    model = Model({None: [turn(call(DELEGATE_TOOL, role="researcher", task="Find alpha"))], "researcher": looping})
    case, _ = use_case(model, subagent_max_iterations=2)
    result = await run(case)
    assert model.seen[-1]["history"][-1]["result"]["status"] == "step_limit"
    assert result["answer"].startswith("orchestrator done")


async def test_tool_error_is_returned_to_the_model_for_recovery():
    model = Model({None: [
        turn(call("update_project", project_id="alpha", changes={})),
        turn(call("update_project", project_id="alpha", changes={"title": "Fixed"})),
    ]})
    case, gateways = use_case(model, failures=1)
    result = await run(case)
    failed = model.seen[1]["history"][-1]
    assert failed["is_error"] and "field required" in failed["result"]["error"]
    assert result["status"] == "prepared"
    assert [s["status"] for s in result["steps"]] == ["failed", "prepared"]


async def test_repeated_tool_errors_cancel_and_preserve_previous_draft():
    model = Model({None: [turn(call("update_project", project_id="alpha", changes={})) for _ in range(4)]})
    case, _ = use_case(model, failures=10, max_tool_errors=2)
    with pytest.raises(AdminAgentExecutionError) as captured:
        await run(case)
    assert "could not be prepared" in str(captured.value)
    assert captured.value.proposal["error"] is True


async def test_token_budget_is_shared_with_subagents():
    model = Model({
        None: [turn(call(DELEGATE_TOOL, role="researcher", task="Find alpha"), tokens=40)],
        "researcher": [turn(call("get_project", project_id="alpha"), tokens=40)],
    })
    case, _ = use_case(model, max_total_tokens=150)
    with pytest.raises(AdminAgentExecutionError, match="token budget"):
        await run(case)


async def test_simple_request_needs_no_subagent():
    model = Model({None: [turn(call("get_project", project_id="alpha")), turn(text="Alpha is published.")]})
    case, _ = use_case(model)
    result = await run(case, "Is alpha published?")
    assert {s["role"] for s in model.seen} == {None}
    assert result["answer"] == "Alpha is published." and result["status"] == "read"


async def test_cached_prompt_tokens_are_recorded_across_agents():
    class Metrics:
        def __init__(self):
            self.tokens = None

        def record_command(self, status): ...
        def record_tool_call(self, name, status): ...
        def record_latency(self, seconds, status): ...

        def record_tokens(self, prompt, completion, cached=0):
            self.tokens = (prompt, completion, cached)

    def cached(*calls, text="", cached_tokens=0):
        return AdminAgentModelTurn("", tuple(calls), text, 100, 5, cached_tokens=cached_tokens)

    model = Model({
        None: [cached(call(DELEGATE_TOOL, role="researcher", task="Find alpha")), cached(text="Done.", cached_tokens=80)],
        "researcher": [cached(text="Alpha found.", cached_tokens=60)],
    })
    metrics = Metrics()
    case, _ = use_case(model)
    case.metrics = metrics
    await run(case)
    assert metrics.tokens == (300, 15, 140)
