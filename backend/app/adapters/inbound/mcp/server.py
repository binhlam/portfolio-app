import functools
import inspect
import json

from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import Field

from app.application.use_cases.portfolio_knowledge import PortfolioKnowledge
from app.application.use_cases.profile import GetProfile
from app.application.use_cases.projects import GetProject, ListProjects
from app.domain.project import ProjectNotFound

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
SearchTerm = Annotated[str, Field(min_length=1, max_length=120)]
ResultLimit = Annotated[int, Field(ge=1, le=20)]
ProjectID = Annotated[str, Field(min_length=1, max_length=100)]


def create_mcp_server(get_project: GetProject, list_projects: ListProjects | None = None, get_profile: GetProfile | None = None, cache=None) -> FastMCP:
    server = FastMCP("Portfolio", instructions="Read current public portfolio evidence. Exclude archived and unpublished records. Distinguish professional, academic, personal and profile-declared experience.")
    knowledge = PortfolioKnowledge(get_project, list_projects, get_profile) if list_projects else None

    def cached(fn):
        @functools.wraps(fn)
        async def wrapped(*args, **kwargs):
            if cache is None:
                return await fn(*args, **kwargs)
            bound = inspect.signature(fn).bind(*args, **kwargs)
            bound.apply_defaults()
            key = "mcp." + fn.__name__ + ":" + json.dumps(bound.arguments, sort_keys=True)
            async def load():
                return json.dumps(await fn(*args, **kwargs), ensure_ascii=False)
            return json.loads(await cache.read(key, load))
        return wrapped

    @server.tool(name="get_project", annotations=READ_ONLY)
    @cached
    async def get_project_tool(project_id: ProjectID) -> dict:
        """Read one public project by exact ID. Includes full article text, challenges, implementation, outcomes and evidence limits. Use for detailed technical questions, not just project discovery."""
        try:
            if knowledge:
                return await knowledge.project(project_id)
            project = await get_project.execute(project_id)
            if project.archive or project.status != "published":
                raise ProjectNotFound(project_id)
            return project.to_dict()
        except ProjectNotFound as exc:
            raise ValueError("No public project exists for this ID.") from exc

    @server.tool(annotations=READ_ONLY)
    async def filter_projects(technologies: list[SearchTerm]) -> dict:
        """Request a visible UI technology filter only when the visitor explicitly asks to filter/show matching cards. Use an empty list to clear the filter. This does not establish skill proficiency."""
        if len(technologies) > 20:
            raise ValueError("At most 20 filters are supported.")
        return {"technologies": technologies, "action": "filter_projects"}

    if knowledge:
        @server.tool(annotations=READ_ONLY)
        @cached
        async def list_portfolio_content() -> dict:
            """List all current public case studies, categories, contribution summaries, technology tags, available sections and interview-topic IDs. Use to inventory or compare the portfolio's coverage."""
            return await knowledge.inventory()

        @server.tool(annotations=READ_ONLY)
        @cached
        async def search_projects(keyword: SearchTerm, limit: ResultLimit = 5) -> list[dict]:
            """Find public projects by name, employer, skill or technical concept, including article body and sections. Returns contribution, implementation and outcome context so one lookup can answer the question. Use a concise keyword, not a whole sentence."""
            return await knowledge.search(keyword, limit)

        @server.tool(annotations=READ_ONLY)
        @cached
        async def get_engineering_background() -> dict:
            """Read Binh's software-engineering background, current profile/education, professional, academic and personal project evidence, skill inventory, challenges, solutions and outcomes. Use for recruiter overviews, strengths, experience comparisons or role-fit questions. Do not infer missing job requirements or assign proficiency ratings."""
            return await knowledge.background()

        @server.tool(annotations=READ_ONLY)
        @cached
        async def get_skill_evidence(skill: SearchTerm, limit: ResultLimit = 5) -> dict:
            """Retrieve concrete project contributions and implementation evidence for a skill or domain. Separates public-profile declarations from case-study evidence, and returns unsupported/not-documented when no match exists. Use for 'what has he done with Kafka/Python/SSO/AI?' questions."""
            return await knowledge.skill_evidence(skill, limit)

        @server.tool(annotations=READ_ONLY)
        @cached
        async def get_interview_preparation(
            audience: Literal["recruiter", "tech_lead"] = "tech_lead",
            topic: SearchTerm = "all", project_id: ProjectID | None = None,
        ) -> dict:
            """Get likely recruiter or tech-lead questions with current project evidence to answer them. Topic is 'all', an interview-topic ID from list_portfolio_content, or a short keyword such as a technology; an unknown topic falls back to matching keywords or all topics, with a topic_note. Optionally restrict to a public project. Questions are preparation prompts, not claims that every answer is documented. Never invent a missing answer."""
            try:
                return await knowledge.interview(audience, topic, project_id)
            except ProjectNotFound as exc:
                raise ValueError("No public project exists for this ID.") from exc

        @server.tool(annotations=READ_ONLY)
        @cached
        async def get_technical_skills() -> dict:
            """Return core_stack, the About-page Tech Stack & Skills list that is the only basis for tech-stack overviews, and separately the project technology tags with linked professional/academic/personal projects. Tags answer questions about one named technology; they are not the core stack and do not rate proficiency or prove deployment."""
            return await knowledge.skills()

    if get_profile:
        @server.tool(annotations=READ_ONLY)
        @cached
        async def get_profile_info() -> dict:
            """Read the current public profile's background, education, career direction and stated availability. These are profile declarations; detailed implementation evidence comes from projects."""
            profile = await get_profile.execute()
            if not profile:
                return {}
            return {"name": profile.name, "title": profile.title, "summary": "\n".join(profile.body),
                    "education": profile.education, "experience": profile.experience,
                    "sources": [{"title": "Public profile", "url": "/about"}]}

        @server.tool(annotations=READ_ONLY)
        @cached
        async def get_contact_info() -> dict:
            """Read the email, GitHub and LinkedIn explicitly published in Binh's public profile."""
            profile = await get_profile.execute()
            if not profile:
                return {}
            return {"email": profile.email, "github": profile.github, "linkedin": profile.linkedin,
                    "sources": [{"title": "Public profile", "url": "/about"}]}

    return server
