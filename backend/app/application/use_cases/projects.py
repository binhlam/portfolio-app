from app.application.ports.repository import ProjectRepository
from app.domain.project import Project, ProjectNotFound, InvalidProjectOrder


class GetProject:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    async def execute(self, project_id: str) -> Project:
        project = await self.repository.get(project_id)
        if project is None:
            raise ProjectNotFound(project_id)
        return project


class ListProjects:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    async def execute(self, status: str | None = "published", *, include_archived: bool = False) -> list[Project]:
        return await self.repository.list(status=status, include_archived=include_archived)


class SaveProject:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    async def execute(self, project: Project) -> Project:
        await self.repository.save(project)
        return await self.repository.get(project.id) or project



class ReorderProjects:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    async def execute(self, project_type: str, project_ids: list[str]) -> list[Project]:
        if project_type not in {"Academic project", "Professional project", "Personal project"}:
            raise InvalidProjectOrder("Unknown project category")
        if len(project_ids) != len(set(project_ids)):
            raise InvalidProjectOrder("Each project must occur exactly once")
        return await self.repository.reorder(project_type, project_ids)
