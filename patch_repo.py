with open("backend/app/adapters/outbound/persistence/repository.py", "r") as f:
    content = f.read()

new_code = """
from app.adapters.outbound.persistence.models import AboutProfile
from app.domain.profile import Profile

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
"""

if "PostgresProfileRepository" not in content:
    with open("backend/app/adapters/outbound/persistence/repository.py", "a") as f:
        f.write("\n" + new_code)
