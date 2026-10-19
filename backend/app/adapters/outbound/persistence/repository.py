from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.persistence.models import AboutProfile, ProjectRecord
from app.domain.profile import Profile
from app.domain.project import Evidence, InvalidProjectOrder, Project, Section


def to_project(row: ProjectRecord) -> Project:
    return Project(
        id=row.id,
        title=row.title,
        summary=row.summary,
        year=row.year,
        context=row.context,
        project_type=getattr(row, "project_type", "Academic project"),
        technologies=tuple(row.technologies),
        thumbnail=row.thumbnail,
        contributions=tuple(row.contributions),
        sections=tuple(
            Section(item["heading"], tuple(item.get("paragraphs", []))) for item in row.sections
        ),
        evidence=tuple(Evidence(**item) for item in row.evidence),
        limitations=tuple(row.limitations),
        status=row.status,
        body_html=row.body_html,
        archive=row.archive,
        display_order=row.display_order,
        revision=row.revision,
    )


class PostgresProjectRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]):
        self.sessions = sessions

    async def get(self, project_id: str) -> Project | None:
        async with self.sessions() as session:
            row = await session.get(ProjectRecord, project_id)
            return to_project(row) if row else None

    async def list(
        self, status: str | None = "published", *, include_archived: bool = False
    ) -> list[Project]:
        async with self.sessions() as session:
            stmt = select(ProjectRecord)
            if not include_archived:
                stmt = stmt.where(ProjectRecord.archive.is_(False))
            if status:
                stmt = stmt.where(ProjectRecord.status == status)
            rows = await session.scalars(
                stmt.order_by(
                    ProjectRecord.project_type, ProjectRecord.display_order, ProjectRecord.id
                )
            )
            return [to_project(row) for row in rows]

    async def save(self, project: Project) -> None:
        async with self.sessions() as session:
            async with session.begin():
                from app.adapters.outbound.persistence.admin_workspace import lock_content

                await lock_content(session)
                record = await session.get(ProjectRecord, project.id, with_for_update=True)
                if record and project.revision != record.revision:
                    raise InvalidProjectOrder("Project changed. Reload before saving.")
                next_revision = record.revision + 1 if record else 1
                if not record or record.project_type != project.project_type:
                    last_order = await session.scalar(
                        select(func.max(ProjectRecord.display_order)).where(
                            ProjectRecord.project_type == project.project_type
                        )
                    )
                    next_order = (last_order if last_order is not None else -1) + 1
                    if not record:
                        record = ProjectRecord(id=project.id)
                        session.add(record)
                    record.display_order = next_order
                # Ordinary editing and archiving never overwrite ordering from stale form data.
                record.title = project.title
                record.summary = project.summary
                record.year = project.year
                record.context = project.context
                record.project_type = project.project_type
                record.technologies = list(project.technologies)
                record.thumbnail = project.thumbnail
                record.contributions = list(project.contributions)
                record.sections = [
                    {"heading": s.heading, "paragraphs": list(s.paragraphs)}
                    for s in project.sections
                ]
                record.evidence = [{"label": e.label, "detail": e.detail} for e in project.evidence]
                record.limitations = list(project.limitations)
                record.status = project.status
                record.body_html = project.body_html
                record.archive = project.archive
                record.revision = next_revision

    async def reorder(self, project_type: str, project_ids: list[str]) -> list[Project]:
        async with self.sessions() as session:
            async with session.begin():
                from app.adapters.outbound.persistence.admin_workspace import lock_content

                await lock_content(session)
                rows = list(
                    await session.scalars(
                        select(ProjectRecord)
                        .where(ProjectRecord.project_type == project_type)
                        .order_by(ProjectRecord.id)
                        .with_for_update()
                    )
                )
                by_id = {row.id: row for row in rows}
                if len(project_ids) != len(set(project_ids)) or set(project_ids) != set(by_id):
                    raise InvalidProjectOrder("The project list changed. Reload it and try again.")
                for index, project_id in enumerate(project_ids):
                    by_id[project_id].display_order = index
                    by_id[project_id].revision += 1
                result = [to_project(by_id[project_id]) for project_id in project_ids]
            return result


def to_profile(row: AboutProfile) -> Profile:
    return Profile(
        name=row.name,
        title=row.title,
        body=tuple(row.body),
        email=row.email,
        linkedin=row.linkedin,
        github=row.github,
        experience=tuple(row.experience),
        education=tuple(row.education),
        tech_stack=tuple(row.tech_stack),
    )


class PostgresProfileRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]):
        self.sessions = sessions

    async def get_main(self) -> Profile | None:
        async with self.sessions() as session:
            row = await session.get(AboutProfile, "main")
            return to_profile(row) if row else None
