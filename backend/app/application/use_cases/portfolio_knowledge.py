"""Read-through portfolio knowledge. Facts remain in the database, never in an FAQ cache."""
from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote

from app.application.use_cases.profile import GetProfile
from app.application.use_cases.projects import GetProject, ListProjects
from app.domain.project import Project, ProjectNotFound


@dataclass(frozen=True)
class InterviewTopic:
    id: str
    title: str
    terms: tuple[str, ...]
    questions: tuple[str, ...]


TOPICS = (
    InterviewTopic("backend-integration", "Backend services and system integration", ("Python", "Go", "Ruby", "Flask", "Rails", "gRPC", "API integration"), (
        "How did you translate an external business record into the application's data model?",
        "Which fields did your service own, and which fields belonged to another system?",
        "What validation and tests are documented for your API changes?",
    )),
    InterviewTopic("event-processing", "Events and asynchronous work", ("Kafka", "Sarama", "Sidekiq"), (
        "What happens between receiving an event and persisting its changes?",
        "When is a message marked, and what happens if processing fails?",
        "What ordering, retry or completion guarantees does the documented implementation establish?",
    )),
    InterviewTopic("authentication-authorization", "Identity, SSO and access control", ("JWT", "OAuth", "Microsoft Graph", "authentication", "authorization"), (
        "How do the V1 cookie/session and V2 Microsoft-token/internal-JWT paths differ?",
        "Where does authentication end and application authorization begin?",
        "How are customer mappings, user origin and record scope preserved across requests?",
    )),
    InterviewTopic("applied-ai-search", "Document extraction and AI retrieval", ("Gemini", "OpenAI", "DINOv2", "pgvector"), (
        "Which steps use an AI model, and which steps use ordinary application code or SQL?",
        "How are text and image embeddings generated and compared?",
        "How do field weights, business filters and final ordering affect Advanced Search?",
    )),
    InterviewTopic("file-orchestration", "File intake and workflow orchestration", ("SharePoint", "Logic Apps", "openpyxl", "pandas"), (
        "Why does the workflow keep both the workbook and a converted PDF?",
        "How does the application result affect publication and temporary-file cleanup?",
        "What concurrency, polling and failure boundaries are documented?",
    )),
    InterviewTopic("data-modeling", "Warehouse modeling and SQL", ("n8n", "Dimensional modeling", "SQL generation"), (
        "How does schema metadata reach the SQL-generation agent?",
        "What is the difference between SQL formatting and semantic or access validation?",
        "Which execution and error-handling paths are actually connected in the saved workflows?",
    )),
    InterviewTopic("replenishment", "Concurrent CSV processing and purchase planning", ("ThreadPoolExecutor", "NumPy", "replenishment"), (
        "How does the service download and split the CSV, and collect concurrent results?",
        "How do demand, available stock, transfers and incoming stock enter the quantity calculation?",
        "How do pack sizes, supplier thresholds, merging and stage/file states affect suggestions?",
    )),
    InterviewTopic("warehouse-erp", "Warehouse operations and ERP integration", ("Odoo", "OpenERP"), (
        "Which receiving, transfer and return features did you work on?",
        "How does a customer return relate to the original picking and reverse stock moves?",
        "Which reported KPI belongs to receiving, and which belongs to selected API improvements?",
    )),
    InterviewTopic("data-retention", "Retention snapshots and background jobs", ("data retention", "payslip", "retained snapshot"), (
        "Why must the retained snapshot exist before asynchronous extraction starts?",
        "How is retained-document retrieval scoped to the user and organisation?",
        "How does snapshot deletion account for associated files and background jobs?",
    )),
    InterviewTopic("ci-security", "Database-aware CI and dependency security", ("Trivy", "Alembic", "GitHub Actions", "Azure DevOps"), (
        "Why do database readiness and migrations precede application tests?",
        "Which severity settings turn a dependency finding into a build failure?",
        "Which outputs are saved configuration counts, and which are measured runtime results?",
    )),
    InterviewTopic("bi-visualization", "BI exploration and metric interpretation", ("Tableau", "Data Visualization"), (
        "How did dashboard selections and hover actions connect the chart and map?",
        "What do the assignment's price, revenue and occupancy formulas actually measure?",
        "What can a historical coursework dashboard establish, and what can it not establish?",
    )),
)

RECRUITER_QUESTIONS = (
    "What is your software-engineering background and current education?",
    "Which projects best demonstrate your backend and integration experience?",
    "Which skills are demonstrated in professional work, and which come from coursework or labs?",
    "What difficult project problem did you address, and what did you personally implement?",
    "What outcomes can you quantify, and what are the limits of those measurements?",
    "What career direction and availability does your current public profile state?",
)

# Search aliases expand retrieval only. They are never added as claims or skills.
ALIASES = {
    "sso": ("sso", "authentication", "microsoft sign-in"),
    "auth": ("authentication", "authorization", "jwt", "oauth"),
    "ai": ("ai", "gemini", "openai", "dinov2", "chatbot"),
    "vector search": ("similarity", "pgvector", "embedding"),
    "postgres": ("postgres", "postgresql"),
    "postgresql": ("postgres", "postgresql"),
    "ci/cd": ("ci", "github actions", "azure devops", "alembic"),
    "rest": ("rest", "api integration", "api"),
    "event driven": ("kafka", "sarama", "event-driven"),
    "collaboration": ("product owners", "operational excellence", "co-authored", "team submission"),
    "operations support": ("daily support", "warehouse operators"),
    "system design": ("architecture", "workflow design", "system design"),
    "testing": ("pytest", "rspec", "test cases", "integration tests"),
    "concurrency": ("ThreadPoolExecutor", "concurrent", "sidekiq"),
    "problem solving": ("project challenges", "how i addressed them"),
}

POLICY = (
    "Only published, non-archived database records are included; this is portfolio coverage, not an exhaustive skills assessment.",
    "Project tags are retrieval labels, not proof of a specific deployment or current proficiency. Keep profile declarations separate from project evidence.",
    "Preserve professional/team, coursework and lab scope. Do not infer sole ownership, tenure extensions or production guarantees from a project date or diagram.",
    "Retain each result's stated scope and limitations. Artifact counts are not performance benchmarks; resume-reported KPIs lack underlying measurement logs here.",
    "Missing evidence means not documented, not that the engineer lacks the skill. Do not invent design rationale, infrastructure, scale, security guarantees or certifications.",
    "Records have a project year, not a publication date. For questions about when a post was published or which is newest, say that no publication date is recorded and name the year as the only basis.",
)

# The About page's "Tech Stack & Skills" list is the only basis for stack overviews.
# Project tags describe individual projects; enumerating them overstates the core stack.
STACK_POLICY = (
    "core_stack is the public About-page Tech Stack & Skills list. For questions about Binh's tech stack, skills, strengths or main technologies, list only core_stack entries, grouped by their categories.",
    "project_technology_tags label individual projects. Never present them as his tech stack and never enumerate them in an overview. Mention one only when the visitor asks about that specific technology or project, and name the project and its scope.",
)


class ArticleText(HTMLParser):
    """Visible text only, including tables/formulas that structured sections may omit."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if not self.hidden and tag in {"p", "h2", "h3", "li", "tr", "pre", "figcaption", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if not self.hidden and tag in {"p", "h2", "h3", "li", "tr", "pre", "figcaption", "td", "th"}:
            self.parts.append("\n" if tag not in {"td", "th"} else " | ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def article_text(project: Project) -> str:
    if project.body_html:
        parser = ArticleText()
        parser.feed(project.body_html)
        return re.sub(r"[ \t]+", " ", "".join(parser.parts)).strip()
    return "\n".join(f"{s.heading}\n" + "\n".join(s.paragraphs) for s in project.sections)


def contains(text: str, term: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", text.casefold()))


def project_text(project: Project) -> str:
    return "\n".join((project.title, project.summary, *project.technologies, *project.contributions, article_text(project)))


def source(project: Project) -> dict:
    return {"id": project.id, "title": project.title, "url": f"/projects/{quote(project.id, safe='')}"}


class ArticleSections(ArticleText):
    def __init__(self):
        super().__init__()
        self.blocks: list[dict] = []
        self.heading = "Overview"
        self.heading_parts: list[str] | None = None

    def flush(self):
        paragraphs = [re.sub(r"[ \t]+", " ", line).strip() for line in "".join(self.parts).splitlines() if line.strip()]
        if paragraphs:
            self.blocks.append({"heading": self.heading, "paragraphs": paragraphs})
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"h2", "h3"} and not self.hidden:
            self.flush()
            self.heading_parts = []
        else:
            super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in {"h2", "h3"} and self.heading_parts is not None:
            self.heading = "".join(self.heading_parts).strip()
            self.heading_parts = None
        else:
            super().handle_endtag(tag)

    def handle_data(self, data):
        if self.heading_parts is not None and not self.hidden:
            self.heading_parts.append(data)
        else:
            super().handle_data(data)


def sections(project: Project, focus: str = "all") -> list[dict]:
    if project.body_html:
        parser = ArticleSections()
        parser.feed(project.body_html)
        parser.flush()
        blocks = parser.blocks
    else:
        blocks = [{"heading": s.heading, "paragraphs": list(s.paragraphs)} for s in project.sections]
    terms = {
        "challenges": ("challenge", "problem"),
        "approach": ("address", "implement", "technical", "workflow", "v1:", "v2:"),
        "outcomes": ("output", "result", "produced", "learn", "limit"),
    }.get(focus, ())
    return [s for s in blocks if not terms or any(t in s["heading"].casefold() for t in terms)]


TOPIC_STOPWORDS = frozenset({"and", "the", "for", "with", "work", "data", "questions", "interview", "topic"})


def resolve_topics(topic: str) -> tuple[list[InterviewTopic], str | None]:
    """Interview topics for an exact ID, "all", or a keyword; never fails on an unknown name.

    Models sometimes guess an ID that does not exist (for example "caching-redis"). A failed call costs
    a round, so an unknown value is read as keywords against each topic's ID, title and technology
    terms, and falls back to all topics. The note tells the model what was used and the valid IDs.
    """
    if topic == "all":
        return list(TOPICS), None
    exact = [t for t in TOPICS if t.id == topic]
    if exact:
        return exact, None
    def keywords(text: str) -> set[str]:
        # Short connecting words such as "and" appear in most titles and would match everything.
        return {w for w in re.split(r"[^a-z0-9]+", text.casefold()) if len(w) > 2 and w not in TOPIC_STOPWORDS}

    words = keywords(topic)
    matched = [t for t in TOPICS if words & keywords(" ".join((t.id, t.title, *t.terms)))]
    ids = ", ".join(t.id for t in TOPICS)
    if matched:
        return matched, (f"No interview topic is named '{topic}'; matched it to: "
                         f"{', '.join(t.id for t in matched)}. Topic IDs: {ids}.")
    return list(TOPICS), (f"No interview topic is named '{topic}' or matches it; showing all topics. "
                          f"Topic IDs: {ids}. Project evidence below is not limited by topic.")


def topic_matches(project: Project, topic: InterviewTopic) -> bool:
    # Classify the project's stated work, not concepts merely mentioned in reference figures or caveats.
    core = " ".join((project.title, project.summary, *project.contributions, *project.technologies))
    return any(contains(core, term) for term in topic.terms)


def brief(project: Project) -> dict:
    return {**source(project), "summary": project.summary, "context": project.context,
            "year": project.year, "project_type": project.project_type,
            "technologies": list(project.technologies), "contributions": list(project.contributions),
            "limitations": list(project.limitations)}


class PortfolioKnowledge:
    def __init__(self, get_project: GetProject, list_projects: ListProjects, get_profile: GetProfile | None = None):
        self.get_project, self.list_projects, self.get_profile = get_project, list_projects, get_profile

    async def public_projects(self) -> list[Project]:
        # Also enforce visibility here if a different repository adapter ignores default filters.
        return [p for p in await self.list_projects.execute() if p.status == "published" and not p.archive]

    async def project(self, project_id: str) -> dict:
        p = await self.get_project.execute(project_id)
        if p.status != "published" or p.archive:
            raise ProjectNotFound(project_id)
        return {**brief(p), "sections": sections(p), "article_text": article_text(p),
                "answer_policy": list(POLICY), "sources": [source(p)]}

    async def inventory(self) -> dict:
        projects = await self.public_projects()
        return {"scope": "Current published, non-archived portfolio", "project_count": len(projects),
                "projects": [{**brief(p), "available_sections": [s["heading"] for s in sections(p)],
                              "interview_topics": [t.id for t in TOPICS if topic_matches(p, t)]} for p in projects],
                "answer_policy": list(POLICY), "sources": [source(p) for p in projects]}

    async def search(self, keyword: str, limit: int = 5) -> list[dict]:
        query = keyword.strip().casefold()
        if not query:
            raise ValueError("A non-empty keyword is required.")
        terms = ALIASES.get(query, (query,))
        projects = await self.public_projects()
        matches = [p for p in projects if any(contains(project_text(p), term) for term in terms)]
        matches.sort(key=lambda p: -sum(contains(" ".join((p.title, *p.technologies)), t) for t in terms))
        return [{**brief(p), "sections": sections(p), "answer_policy": list(POLICY)} for p in matches[:limit]]

    async def core_stack(self) -> list[dict]:
        profile = await self.get_profile.execute() if self.get_profile else None
        return list(profile.tech_stack) if profile else []

    async def skills(self) -> dict:
        projects = await self.public_projects()
        catalog: dict[str, dict] = {}
        for p in projects:
            for tag in p.technologies:
                key = tag.casefold()
                row = catalog.setdefault(key, {"technology": tag, "basis": "project technology tag; not part of the core stack unless listed in core_stack",
                                               "professional_projects": [], "academic_projects": [], "personal_projects": []})
                bucket = {"Professional project": "professional_projects", "Personal project": "personal_projects"}.get(p.project_type, "academic_projects")
                row[bucket].append(source(p))
        core = await self.core_stack()
        return {"core_stack": core, "stack_policy": list(STACK_POLICY),
                "project_technology_tags": list(catalog.values()),
                "answer_policy": list(POLICY), "sources": ([{"title": "Public profile", "url": "/about"}] if core else []) + [source(p) for p in projects]}

    async def skill_evidence(self, skill: str, limit: int = 5) -> dict:
        projects = await self.search(skill, limit)
        profile = await self.get_profile.execute() if self.get_profile else None
        terms = ALIASES.get(skill.strip().casefold(), (skill.strip(),))
        declarations = [item for group in profile.tech_stack for item in group.get("items", [])
                        if any(contains(item, t) for t in terms)] if profile else []
        return {"requested_skill": skill, "documented_in_projects": bool(projects),
                "projects": projects, "profile_declarations": declarations,
                "answer_policy": list(POLICY), "sources": [{"id": p['id'], "title": p['title'], "url": p['url']} for p in projects] + ([{"title": "Public profile", "url": "/about"}] if declarations else [])}

    async def background(self) -> dict:
        projects = await self.public_projects()
        profile = await self.get_profile.execute() if self.get_profile else None
        public_profile = {"name": profile.name, "title": profile.title, "summary": list(profile.body),
                          "experience": list(profile.experience), "education": list(profile.education)} if profile else None
        domains = []
        for t in TOPICS:
            matched = [p for p in projects if topic_matches(p, t)]
            if matched:
                domains.append({"topic": t.id, "name": t.title, "projects": [source(p) for p in matched]})
        return {"profile": public_profile, "engineering_domains": domains,
                # Highlights omit technology tags so an overview cannot turn them into a stack list.
                "project_highlights": [{**{k: v for k, v in brief(p).items() if k != "technologies"},
                                        "challenges": sections(p, "challenges"),
                                        "approach": sections(p, "approach"), "outcomes": sections(p, "outcomes")} for p in projects],
                "core_stack": await self.core_stack(), "stack_policy": list(STACK_POLICY), "answer_policy": list(POLICY),
                "sources": [source(p) for p in projects] + ([{"title": "Public profile", "url": "/about"}] if profile else [])}

    async def interview(self, audience: str = "tech_lead", topic: str = "all", project_id: str | None = None) -> dict:
        if audience not in {"recruiter", "tech_lead"}:
            raise ValueError("Unknown interview audience.")
        projects = await self.public_projects()
        if project_id:
            projects = [p for p in projects if p.id == project_id]
            if not projects:
                raise ProjectNotFound(project_id)
        chosen, topic_note = resolve_topics(topic)
        groups = []
        for t in chosen:
            matched = [p for p in projects if topic_matches(p, t)]
            if matched:
                groups.append({"topic": t.id, "name": t.title, "questions": list(t.questions),
                               "answer_project_ids": [p.id for p in matched]})
        if topic != "all" and groups and len(chosen) < len(TOPICS):
            # A narrowed topic returns only the projects that answer it, so the evidence and the
            # sources shown under the answer stay limited to that topic.
            answering = {pid for g in groups for pid in g["answer_project_ids"]}
            projects = [p for p in projects if p.id in answering]
        note = {"topic_note": topic_note} if topic_note else {}
        return {**note, "audience": audience, "general_questions": list(RECRUITER_QUESTIONS) if audience == "recruiter" else [
                    "Which technical challenge did you address, and how did the implementation resolve it?",
                    "What limitations or failure cases does the current project account disclose?",
                    "Which outcomes are measurements and which are inspectable artifact counts?"],
                "topics": groups, "projects": [{**brief(p), "sections": sections(p)} for p in projects],
                "profile": (await self.background())["profile"] if audience == "recruiter" else None,
                "answer_policy": list(POLICY), "sources": [source(p) for p in projects] + ([{"title": "Public profile", "url": "/about"}] if audience == "recruiter" and self.get_profile else [])}
