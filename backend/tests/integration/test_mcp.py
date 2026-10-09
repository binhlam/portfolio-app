import pytest
from fastmcp import Client

from app.adapters.inbound.mcp.server import create_mcp_server
from app.adapters.outbound.mcp.client import MCPToolGateway
from app.application.ports.chat import ToolUnavailable
from app.application.use_cases.projects import GetProject, ListProjects


async def test_real_mcp_discovery_schema_and_retrieval(project, repository):
    gateway = MCPToolGateway(create_mcp_server(GetProject(repository), ListProjects(repository)))
    definitions = await gateway.discover()
    assert set(tool.name for tool in definitions) == {"get_project", "filter_projects", "search_projects", "list_portfolio_content", "get_engineering_background", "get_skill_evidence", "get_interview_preparation", "get_technical_skills"}
    get_project_tool = next(t for t in definitions if t.name == "get_project")
    assert get_project_tool.input_schema["required"] == ["project_id"]
    result = await gateway.call("get_project", {"project_id": project.id})
    assert result["id"] == project.id
    assert "Professional" in result["context"] or "Academic" in result["context"]
    assert result["contributions"] == list(project.contributions)


async def test_missing_project_returns_tool_failure(repository):
    gateway = MCPToolGateway(create_mcp_server(GetProject(repository)))
    with pytest.raises(ToolUnavailable):
        await gateway.call("get_project", {"project_id": "missing"})


async def test_mcp_rejects_missing_required_input(repository):
    server = create_mcp_server(GetProject(repository))
    async with Client(server) as client:
        with pytest.raises(Exception):
            await client.call_tool("get_project", {})



async def test_real_mcp_knowledge_tools_and_visibility(project, repository):
    from dataclasses import replace
    gateway = MCPToolGateway(create_mcp_server(GetProject(repository), ListProjects(repository)))
    inventory = await gateway.call("list_portfolio_content", {})
    assert inventory["project_count"] == 1
    assert inventory["projects"][0]["id"] == project.id
    background = await gateway.call("get_engineering_background", {})
    assert background["project_highlights"][0]["contributions"] == list(project.contributions)
    prep = await gateway.call("get_interview_preparation", {"audience": "recruiter"})
    assert len(prep["general_questions"]) == 6
    await repository.save(replace(project, archive=True))
    assert (await gateway.call("list_portfolio_content", {}))["project_count"] == 0
    assert await gateway.call("search_projects", {"keyword": "AI"}) == []
    with pytest.raises(ToolUnavailable):
        await gateway.call("get_project", {"project_id": project.id})


async def test_real_mcp_validates_new_function_arguments(repository):
    gateway = MCPToolGateway(create_mcp_server(GetProject(repository), ListProjects(repository)))
    for name, args in [("get_skill_evidence", {"skill": "Kafka", "limit": 0}),
                       ("get_interview_preparation", {"audience": "admin"}),
                       ("search_projects", {"keyword": ""})]:
        with pytest.raises(ToolUnavailable):
            await gateway.call(name, args)
