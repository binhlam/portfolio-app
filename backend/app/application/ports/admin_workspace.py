"""Ports for private admin proposals. Preparation never writes live content."""

from typing import Any, Protocol


class ProposalConflict(ValueError):
    pass


class ProposalNotFound(ValueError):
    pass


class AdminWorkspaceStore(Protocol):
    async def read(self, resource: str, target: str = "") -> Any: ...
    async def begin(
        self, owner: str, conversation_id: str, proposal_id: str | None, revision: int | None
    ) -> dict: ...
    async def finish(
        self,
        owner: str,
        proposal: dict,
        operations: list[dict],
        messages: list[dict],
        error: bool = False,
    ) -> dict: ...
    async def get(self, owner: str, proposal_id: str) -> dict: ...
    async def decide(
        self,
        owner: str,
        proposal_id: str,
        revision: int,
        digest: str,
        approve: bool,
        idempotency_key: str,
    ) -> dict: ...
