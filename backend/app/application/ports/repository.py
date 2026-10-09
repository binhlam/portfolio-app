from __future__ import annotations

from typing import Protocol

from app.domain.profile import Profile
from app.domain.project import Project


class ProjectRepository(Protocol):
    async def get(self, project_id: str) -> Project | None: ...

    async def list(self, status: str | None = "published", *, include_archived: bool = False) -> list[Project]: ...

    async def save(self, project: Project) -> None: ...


    async def reorder(self, project_type: str, project_ids: list[str]) -> list[Project]: ...


class ProfileRepository(Protocol):
    async def get_main(self) -> "Profile | None": ...
