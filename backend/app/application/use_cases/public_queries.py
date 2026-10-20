"""Read models for public HTTP responses, separate from command entities."""

import json
from collections.abc import Awaitable, Callable

from app.application.ports.query_cache import QueryCache
from app.domain.project import ProjectNotFound


class PublicQueries:
    def __init__(self, get_project, list_projects, cache: QueryCache, project_view):
        self.get_project = get_project
        self.list_projects = list_projects
        self.cache = cache
        self.project_view = project_view

    async def json(self, name: str, arguments: dict, load: Callable[[], Awaitable[object]]) -> str:
        key = name + ":" + json.dumps(arguments, sort_keys=True, separators=(",", ":"))

        async def encode():
            return json.dumps(await load(), ensure_ascii=False, separators=(",", ":"))

        return await self.cache.read(key, encode)

    async def projects(self) -> str:
        async def load():
            items = await self.list_projects.execute()
            return [
                self.project_view(p.to_dict())
                for p in items
                if p.status == "published" and not p.archive
            ]

        return await self.json("http.projects", {}, load)

    async def project(self, project_id: str) -> str:
        async def load():
            p = await self.get_project.execute(project_id)
            if p.status != "published" or p.archive:
                raise ProjectNotFound(project_id)
            return self.project_view(p.to_dict())

        return await self.json("http.project", {"id": project_id}, load)
