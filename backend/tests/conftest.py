import json
from pathlib import Path

import pytest

from app.domain.project import Evidence, Project, Section


@pytest.fixture
def project():
    data = json.loads((Path(__file__).parents[1] / "data/projects.json").read_text())[0]
    return Project(
        **{key: data[key] for key in ("id", "title", "summary", "year", "context")},
        thumbnail=data.get("thumbnail"),
        technologies=tuple(data["technologies"]), contributions=tuple(data["contributions"]),
        sections=tuple(Section(item["heading"], tuple(item["paragraphs"])) for item in data["sections"]),
        evidence=tuple(Evidence(**item) for item in data["evidence"]),
        limitations=tuple(data["limitations"]),
        status="published",
        project_type=data.get("project_type", "Academic project"),
        body_html=None,
    )


class MemoryRepository:
    def __init__(self, project):
        self.project = project

    async def get(self, project_id):
        return self.project if project_id == self.project.id else None

    async def list(self, status: str | None = "published", *, include_archived: bool = False):
        if self.project.archive and not include_archived:
            return []
        if status and self.project.status != status:
            return []
        return [self.project]

    async def save(self, project: Project) -> None:
        self.project = project


@pytest.fixture
def repository(project):
    return MemoryRepository(project)


@pytest.fixture
def no_retry_pause(monkeypatch):
    """The Claude adapter's one quick retry of a transient failure happens without waiting."""
    async def instant(_seconds):
        return None
    monkeypatch.setattr("app.adapters.outbound.ai.claude.asyncio.sleep", instant)
