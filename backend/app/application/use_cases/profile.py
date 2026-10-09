from app.application.ports.repository import ProfileRepository
from app.domain.profile import Profile


class GetProfile:
    def __init__(self, repository: ProfileRepository):
        self.repository = repository

    async def execute(self) -> Profile | None:
        return await self.repository.get_main()
