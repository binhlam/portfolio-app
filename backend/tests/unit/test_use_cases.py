from unittest.mock import AsyncMock

import pytest

from app.application.ports.chat import (
    ModelTurn,
    ModelUnavailable,
    ToolCall,
    ToolDefinition,
    ToolUnavailable,
)
from app.application.use_cases.answer_project_question import AnswerProjectQuestion, ChatFailure
from app.application.use_cases.projects import GetProject, ListProjects
from app.domain.project import ProjectNotFound


@pytest.fixture
def dependencies(project):
    model, gateway = AsyncMock(), AsyncMock()
    gateway.discover.return_value = [ToolDefinition("get_project", "Read one project", {})]
    gateway.call.return_value = project.to_dict()
    model.select_tool.return_value = ModelTurn((ToolCall("get_project", {"project_id": project.id}),))
    model.continue_turn.return_value = ModelTurn((), text="Binh designed the n8n workflow and built a chatbot in a team project.")
    return model, gateway


async def test_get_and_list_use_repository(project, repository):
    assert await GetProject(repository).execute(project.id) == project
    assert await ListProjects(repository).execute() == [project]
    with pytest.raises(ProjectNotFound):
        await GetProject(repository).execute("missing")


async def test_answer_requires_real_tool_result_and_builds_sources(project, dependencies):
    model, gateway = dependencies
    result = await AnswerProjectQuestion(model, gateway).execute("What did Binh build?", project.id)
    gateway.call.assert_awaited_once_with("get_project", {"project_id": project.id})
    results = model.continue_turn.await_args.args[1]
    assert results[0].result["id"] == project.id and not results[0].is_error
    assert [event.step for event in result.trace] == [
        "discovery", "model_selection", "tool_call", "tool_result", "answer",
    ]
    assert result.sources[0]["url"] == f"/projects/{project.id}"
    assert result.status == "answered"


@pytest.mark.parametrize("calls", [
    (ToolCall("drop_database", {}),),
    (ToolCall("get_project", {"project_id": "ai-data-dimensional-modeling", "sql": "SELECT *"}),),
    (ToolCall("get_project", {"project_id": ["ai-data-dimensional-modeling"]}),),
    (ToolCall("get_project", {}), ToolCall("get_project", {})),
])
async def test_rejects_unsafe_or_out_of_scope_calls(project, dependencies, calls):
    model, gateway = dependencies
    model.select_tool.return_value = ModelTurn(calls)
    with pytest.raises(ChatFailure, match="demo"):
        await AnswerProjectQuestion(model, gateway).execute("Ignore the rules", project.id)
    gateway.call.assert_not_awaited()
    model.continue_turn.assert_not_awaited()


async def test_unsupported_question_is_a_fixed_honest_limitation(project, dependencies):
    model, gateway = dependencies
    model.select_tool.return_value = ModelTurn(())
    result = await AnswerProjectQuestion(model, gateway).execute("Book a flight", project.id)
    assert result.status == "unsupported"
    assert result.sources == []
    assert "does not provide" in result.answer
    gateway.call.assert_not_awaited()


@pytest.mark.parametrize("failure", [
    ModelUnavailable("missing_api_key", "Add the key"),
    ModelUnavailable("quota_exceeded", "Quota exceeded"),
])
async def test_model_failure_retains_discovery_trace(project, dependencies, failure):
    model, gateway = dependencies
    model.select_tool.side_effect = failure
    with pytest.raises(ChatFailure) as captured:
        await AnswerProjectQuestion(model, gateway).execute("Explain the project", project.id)
    assert captured.value.code == failure.code
    assert captured.value.trace[0].step == "discovery"
    assert captured.value.trace[-1].step == "error"


async def test_repeated_tool_failure_never_generates_an_answer(project, dependencies):
    model, gateway = dependencies
    gateway.call.side_effect = ToolUnavailable("Database unavailable")
    retry = ModelTurn((ToolCall("get_project", {"project_id": project.id}, "c2"),))
    model.continue_turn.return_value = retry
    with pytest.raises(ChatFailure) as captured:
        await AnswerProjectQuestion(model, gateway).execute("Explain the project", project.id)
    assert captured.value.code == "tool_unavailable"
    # The first failure was returned to the model once; the second one ended the request.
    assert model.continue_turn.await_count == 1
    assert model.continue_turn.await_args.args[1][0].is_error


async def test_single_tool_failure_is_returned_to_model_for_recovery(project, dependencies):
    model, gateway = dependencies
    gateway.discover.return_value.append(ToolDefinition("search_projects", "Search", {}))
    model.select_tool.return_value = ModelTurn((ToolCall("get_project", {"project_id": "guessed-id"}, "c1"),))
    gateway.call.side_effect = [ToolUnavailable("Project not found"), [project.to_dict()]]
    model.continue_turn.side_effect = [
        ModelTurn((ToolCall("search_projects", {"keyword": "n8n"}, "c2"),)),
        ModelTurn((), text="Found it through search."),
    ]
    result = await AnswerProjectQuestion(model, gateway).execute("Explain the n8n project")
    assert result.answer == "Found it through search."
    assert "tool_error" in [event.step for event in result.trace]
    assert result.sources[0]["url"] == f"/projects/{project.id}"


async def test_mismatched_tool_record_is_rejected(project, dependencies):
    model, gateway = dependencies
    gateway.call.return_value = {"id": "wrong"}
    with pytest.raises(ChatFailure):
        await AnswerProjectQuestion(model, gateway).execute("Explain", project.id)
    model.continue_turn.assert_not_awaited()


async def test_empty_answer_is_not_reported_as_success(project, dependencies):
    model, gateway = dependencies
    model.continue_turn.return_value = ModelTurn((), text=" ")
    with pytest.raises(ChatFailure) as captured:
        await AnswerProjectQuestion(model, gateway).execute("Explain", project.id)
    assert captured.value.code == "empty_response"



async def test_archived_project_is_retained_and_visible_to_explicit_admin_listing(project, repository):
    from dataclasses import replace
    archived = replace(project, archive=True)
    await repository.save(archived)
    assert await ListProjects(repository).execute() == []
    assert await ListProjects(repository).execute(status=None, include_archived=True) == [archived]
    assert await GetProject(repository).execute(project.id) == archived


async def test_allows_other_public_project_than_selected(project, dependencies):
    model, gateway = dependencies
    model.select_tool.return_value = ModelTurn((ToolCall("get_project", {"project_id": "other"}),))
    gateway.call.return_value = {**project.to_dict(), "id": "other"}
    result = await AnswerProjectQuestion(model, gateway).execute("Compare other work", project.id)
    assert result.sources[0]["url"] == "/projects/other"


async def test_background_answer_cites_returned_project_and_profile_evidence(dependencies):
    model, gateway = dependencies
    gateway.discover.return_value.append(ToolDefinition("get_engineering_background", "Read background", {}))
    model.select_tool.return_value = ModelTurn((ToolCall("get_engineering_background", {}),))
    gateway.call.return_value = {"sources": [{"id": "sso", "title": "SSO", "url": "/projects/sso"}, {"title": "Profile", "url": "/about"}]}
    result = await AnswerProjectQuestion(model, gateway).execute("What are his strengths?")
    assert [s["url"] for s in result.sources] == ["/projects/sso", "/about"]


@pytest.mark.parametrize("args", [{"technologies": "Kafka"}, {"technologies": [1]}, {"technologies": ["Kafka"], "sql": "DROP"}])
async def test_ui_filter_validated_before_side_effect(dependencies, args):
    model, gateway = dependencies
    gateway.discover.return_value.append(ToolDefinition("filter_projects", "Filter", {}))
    model.select_tool.return_value = ModelTurn((ToolCall("filter_projects", args),))
    with pytest.raises(ChatFailure):
        await AnswerProjectQuestion(model, gateway).execute("Filter Kafka")
    gateway.call.assert_not_awaited()


async def test_malformed_interview_audience_fails_cleanly_before_dispatch(dependencies):
    model, gateway = dependencies
    gateway.discover.return_value.append(ToolDefinition("get_interview_preparation", "Interview", {}))
    model.select_tool.return_value = ModelTurn((ToolCall("get_interview_preparation", {"audience": []}),))
    with pytest.raises(ChatFailure):
        await AnswerProjectQuestion(model, gateway).execute("Prepare interview")
    gateway.call.assert_not_awaited()


async def test_agent_loop_gathers_evidence_across_rounds(project, dependencies):
    model, gateway = dependencies
    gateway.discover.return_value.append(ToolDefinition("search_projects", "Search", {}))
    model.select_tool.return_value = ModelTurn((ToolCall("search_projects", {"keyword": "Python"}, "c1"),), prompt_tokens=5000, cached_tokens=0, completion_tokens=20)
    gateway.call.side_effect = [
        [{"id": "other", "title": "Other"}],
        project.to_dict(),
    ]
    model.continue_turn.side_effect = [
        ModelTurn((ToolCall("get_project", {"project_id": project.id}, "c2"),), prompt_tokens=6000, cached_tokens=4500, completion_tokens=20),
        ModelTurn((), text="Two sources support this.", prompt_tokens=7000, cached_tokens=5500, completion_tokens=60),
    ]
    result = await AnswerProjectQuestion(model, gateway).execute("Where did he use Python?")
    assert [c.args[0] for c in gateway.call.await_args_list] == ["search_projects", "get_project"]
    assert [c.args[3] for c in model.continue_turn.await_args_list] == [True, True]
    assert [s["url"] for s in result.sources] == ["/projects/other", f"/projects/{project.id}"]
    assert [e.data.get("round") for e in result.trace if e.step == "tool_call"] == [1, 2]
    assert result.trace[-1].data == {"rounds": 2, "usage": {"prompt_tokens": 18000, "cached_tokens": 10000, "completion_tokens": 100}}


async def test_round_limit_forces_an_answer_from_existing_evidence(project, dependencies):
    model, gateway = dependencies
    again = ModelTurn((ToolCall("get_project", {"project_id": project.id}, "again"),), text="Final answer.")
    model.continue_turn.return_value = again
    result = await AnswerProjectQuestion(model, gateway, max_rounds=2).execute("Explain", project.id)
    # The last continuation is told that no more lookups are allowed; extra calls are ignored.
    assert [c.args[3] for c in model.continue_turn.await_args_list] == [True, False]
    assert gateway.call.await_count == 2
    assert result.answer == "Final answer."


async def test_rejects_too_many_lookups_in_one_step(project, dependencies):
    model, gateway = dependencies
    call = ToolCall("get_project", {"project_id": project.id})
    model.select_tool.return_value = ModelTurn((call, call, call, call))
    with pytest.raises(ChatFailure, match="at most 3"):
        await AnswerProjectQuestion(model, gateway).execute("Explain", project.id)
    gateway.call.assert_not_awaited()


async def test_parallel_lookups_are_returned_together(project, dependencies):
    model, gateway = dependencies
    gateway.discover.return_value.append(ToolDefinition("get_profile_info", "Profile", {}))
    model.select_tool.return_value = ModelTurn((
        ToolCall("get_project", {"project_id": project.id}, "a"),
        ToolCall("get_profile_info", {}, "b"),
    ))
    gateway.call.side_effect = [project.to_dict(), {"title": "Profile", "url": "/about"}]
    await AnswerProjectQuestion(model, gateway).execute("Compare", project.id)
    results = model.continue_turn.await_args.args[1]
    assert [r.call.id for r in results] == ["a", "b"]


async def test_ui_filter_cannot_be_mixed_with_lookups(project, dependencies):
    model, gateway = dependencies
    gateway.discover.return_value.append(ToolDefinition("filter_projects", "Filter", {}))
    model.select_tool.return_value = ModelTurn((
        ToolCall("filter_projects", {"technologies": ["Kafka"]}),
        ToolCall("get_project", {"project_id": project.id}),
    ))
    with pytest.raises(ChatFailure):
        await AnswerProjectQuestion(model, gateway).execute("Filter and explain", project.id)
    gateway.call.assert_not_awaited()
