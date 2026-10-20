from collections.abc import Awaitable, Callable
from typing import Protocol


class QueryCache(Protocol):
    async def read(self, key: str, load: Callable[[], Awaitable[str]]) -> str: ...


class UncachedQueries:
    async def read(self, key: str, load: Callable[[], Awaitable[str]]) -> str:
        return await load()
