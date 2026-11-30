from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from app.application.use_cases.portfolio_knowledge import PortfolioKnowledge
from app.application.use_cases.projects import GetProject, ListProjects
from app.domain.project import ProjectNotFound, Section


class Records:
    def __init__(self, records):
        self.records = {p.id: p for p in records}

    async def get(self, project_id):
        return self.records.get(project_id)

    async def list(self, **kwargs):
        # Deliberately ignore visibility filters: the public use case must defend its scope too.
        return list(self.records.values())


def knowledge(records, profile=None):
    repo = Records(records)
    return PortfolioKnowledge(GetProject(repo), ListProjects(repo), profile), repo


async def test_public_knowledge_excludes_archives_and_drafts_even_on_exact_lookup(project):
    archived = replace(project, id="archived", archive=True)
    draft = replace(project, id="draft", status="draft")
    use_case, _ = knowledge([project, archived, draft])
    assert (await use_case.inventory())["project_count"] == 1
    assert [p["id"] for p in await use_case.search("AI")] == [project.id]
    for project_id in ("archived", "draft"):
        with pytest.raises(ProjectNotFound):
            await use_case.project(project_id)
        with pytest.raises(ProjectNotFound):
            await use_case.interview(project_id=project_id)


async def test_current_body_and_tables_are_available_not_just_stale_metadata(project):
    p = replace(project, body_html="<h2>Technical implementation</h2><p>Kafka offsets are marked after the handler.</p><pre>SELECT sku</pre><table><tr><td>Batch limit</td><td>30</td></tr></table><script>private_script</script>")
    use_case, repo = knowledge([p])
    assert (await use_case.search("offsets"))[0]["id"] == p.id
    text = (await use_case.project(p.id))["article_text"]
    assert "SELECT sku" in text and "30" in text and "private_script" not in text
    repo.records[p.id] = replace(p, summary="Revised description", body_html="<p>Current version uses a snapshot lifecycle.</p>", sections=(Section("Current section", ("Fresh context",)),))
    assert await use_case.search("offsets") == []
    fresh = await use_case.project(p.id)
    assert fresh["summary"] == "Revised description"
    assert fresh["sections"][0]["heading"] == "Overview"
    assert "Fresh context" not in str(fresh["sections"])
    assert "Fresh context" not in fresh["article_text"]  # body is authoritative, not a stale copy


async def test_skill_inventory_separates_scope_and_does_not_invent_proficiency(project):
    academic = replace(project, id="academic", project_type="Academic project", technologies=("Python", "AWS"))
    professional = replace(project, id="professional", project_type="Professional project", technologies=("Python",))
    personal = replace(project, id="personal", project_type="Personal project", technologies=("Python",))
    use_case, _ = knowledge([academic, professional, personal])
    skills = (await use_case.skills())["project_technology_tags"]
    python = next(s for s in skills if s["technology"] == "Python")
    assert [p["id"] for p in python["professional_projects"]] == ["professional"]
    assert [p["id"] for p in python["academic_projects"]] == ["academic"]
    assert [p["id"] for p in python["personal_projects"]] == ["personal"]
    assert not any("proficiency" in s for s in skills)
    missing = await use_case.skill_evidence("Kubernetes")
    assert missing["documented_in_projects"] is False
    assert missing["projects"] == []
    aws = await use_case.skill_evidence("AWS")
    assert aws["documented_in_projects"] is True
    assert any("tags" in s.lower() for s in aws["answer_policy"])


async def test_profile_only_skill_is_declared_not_presented_as_project_evidence(project):
    from app.domain.profile import Profile
    profile = AsyncMock()
    profile.execute.return_value = Profile(name="Binh", title="Engineer", body=("Public summary",), email=None, linkedin=None, github=None,
                                           experience=(), education=(), tech_stack=({"category": "Monitoring", "items": ["Grafana (initial experience)"]},))
    use_case, _ = knowledge([project], profile)
    result = await use_case.skill_evidence("Grafana")
    assert result["documented_in_projects"] is False
    assert result["profile_declarations"] == ["Grafana (initial experience)"]
    assert result["sources"] == [{"title": "Public profile", "url": "/about"}]


async def test_stack_overview_uses_about_list_not_project_tags(project):
    """A visitor asked for Binh's tech stack and got every project tag (Rails, BigQuery, RSpec...)."""
    from app.domain.profile import Profile
    about = ({"category": "Backend Development", "items": ["Python", "FastAPI / Flask"]},)
    profile = AsyncMock()
    profile.execute.return_value = Profile(name="Binh", title="Engineer", body=("Summary",), email=None, linkedin=None, github=None,
                                           experience=(), education=(), tech_stack=about)
    rails = replace(project, id="rails", project_type="Professional project", technologies=("Ruby", "Rails", "RSpec"))
    use_case, _ = knowledge([rails], profile)
    skills = await use_case.skills()
    assert skills["core_stack"] == list(about)
    assert "Rails" not in str(skills["core_stack"])
    assert any(t["technology"] == "Rails" for t in skills["project_technology_tags"])
    assert any("only core_stack" in rule for rule in skills["stack_policy"])
    background = await use_case.background()
    assert background["core_stack"] == list(about)
    assert "Rails" not in str(background)
    assert all("technologies" not in h for h in background["project_highlights"])
    evidence = await use_case.skill_evidence("Rails")
    assert [p["id"] for p in evidence["projects"]] == ["rails"]


async def test_interview_prompts_have_current_answer_context_and_honest_limits(project):
    p = replace(project, technologies=("JWT", "OAuth 2.0"), body_html="<p>V1 session and V2 internal JWT.</p>")
    use_case, _ = knowledge([p])
    prep = await use_case.interview("tech_lead", "authentication-authorization", p.id)
    assert len(prep["topics"]) == 1
    assert prep["topics"][0]["answer_project_ids"] == [p.id]
    assert any("V1" in q and "V2" in q for q in prep["topics"][0]["questions"])
    assert prep["projects"][0]["contributions"] == list(p.contributions)
    assert prep["projects"][0]["limitations"] == list(p.limitations)
    assert "topic_note" not in prep


async def test_guessed_interview_topic_falls_back_instead_of_failing(project):
    """A model once guessed "caching-redis"; that cost a failed lookup round."""
    p = replace(project, technologies=("JWT", "Kafka"), body_html="<p>Kafka consumers and JWT checks.</p>")
    use_case, _ = knowledge([p])
    unknown = await use_case.interview("tech_lead", "caching-redis")
    assert "No interview topic is named 'caching-redis'" in unknown["topic_note"]
    assert "event-processing" in unknown["topic_note"] and "authentication-authorization" in unknown["topic_note"]
    assert {t["topic"] for t in unknown["topics"]} >= {"event-processing", "authentication-authorization"}
    assert unknown["projects"][0]["id"] == p.id
    keyword = await use_case.interview("tech_lead", "Kafka events")
    assert [t["topic"] for t in keyword["topics"]] == ["event-processing"]
    assert "matched it to: event-processing" in keyword["topic_note"]
    # Connecting words must not match every title ("Events and asynchronous work", ...).
    connected = await use_case.interview("tech_lead", "caching and redis")
    assert "showing all topics" in connected["topic_note"]


async def test_sso_alias_retrieves_authentication_without_fabricating_a_tag(project):
    p = replace(project, title="Microsoft Sign-In", technologies=("JWT",), body_html="<p>Authentication uses an internal JWT.</p>")
    use_case, _ = knowledge([p])
    found = await use_case.search("SSO")
    assert len(found) == 1
    assert found[0]["technologies"] == ["JWT"]


async def test_body_only_editor_change_updates_answer_sections_without_metadata_sync(project):
    p = replace(project, sections=(Section("Old", ("Old facts",)),), body_html="<h2>New implementation</h2><p>Fresh database content.</p><table><tr><td>Limit</td><td>30</td></tr></table>")
    use_case, _ = knowledge([p])
    result = await use_case.project(p.id)
    assert result["sections"][0]["heading"] == "New implementation"
    assert "Fresh database content" in str(result["sections"])
    assert "30" in str(result["sections"])
    assert "Old facts" not in str(result)
    assert (await use_case.inventory())["projects"][0]["available_sections"] == ["New implementation"]


async def test_working_practice_query_uses_explicit_contribution_not_a_personality_rating(project):
    p = replace(project, contributions=("Worked with Product Owners and Operational Excellence on purchase planning.",))
    use_case, _ = knowledge([p])
    result = await use_case.skill_evidence("collaboration")
    assert result["documented_in_projects"] is True
    assert result["projects"][0]["contributions"] == list(p.contributions)
    assert (await use_case.skill_evidence("leadership"))["documented_in_projects"] is False


async def test_narrowed_interview_topic_returns_only_its_projects_and_sources(project):
    """A Redis/Kafka question once listed every project as a source under the answer."""
    kafka = replace(project, id="kafka", title="Kafka consumers", technologies=("Kafka",))
    other = replace(project, id="other", title="Dashboard", technologies=("Tableau",), body_html="<p>Charts.</p>")
    use_case, _ = knowledge([kafka, other])
    narrowed = await use_case.interview("tech_lead", "event-processing")
    assert [p["id"] for p in narrowed["projects"]] == ["kafka"]
    assert [s["title"] for s in narrowed["sources"]] == ["Kafka consumers"]
    everything = await use_case.interview("tech_lead", "all")
    assert {p["id"] for p in everything["projects"]} == {"kafka", "other"}


async def test_answer_policy_says_there_is_no_publication_date(project):
    use_case, _ = knowledge([project])
    policy = " ".join((await use_case.inventory())["answer_policy"])
    assert "no publication date is recorded" in policy


def test_admin_prompt_says_there_is_no_publication_date():
    from app.adapters.outbound.ai.prompts import ADMIN_SYSTEM_INSTRUCTION
    assert "no publication date is recorded" in ADMIN_SYSTEM_INSTRUCTION
