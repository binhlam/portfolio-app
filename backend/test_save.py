import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.adapters.outbound.persistence.models import ProjectRecord
from app.adapters.outbound.persistence.repository import PostgresProjectRepository
from app.domain.project import Project

engine = create_async_engine("postgresql+psycopg://portfolio_owner:REMOVED_DB_PASSWORD@localhost:5432/portfolio")
sessions = async_sessionmaker(engine, expire_on_commit=False)

async def main():
    repo = PostgresProjectRepository(sessions)
    p = await repo.get("ai-data-dimensional-modeling")
    
    # modify it
    p_new = Project(
        id=p.id,
        title=p.title,
        summary=p.summary,
        year=p.year,
        context=p.context,
        technologies=p.technologies,
        thumbnail=p.thumbnail,
        contributions=tuple(),
        sections=tuple(),
        evidence=tuple(),
        limitations=tuple(),
        status="published",
        body_html="<p>Test</p>"
    )
    
    try:
        await repo.save(p_new)
        print("Success")
    except Exception as e:
        print("Error:", repr(e))

asyncio.run(main())
