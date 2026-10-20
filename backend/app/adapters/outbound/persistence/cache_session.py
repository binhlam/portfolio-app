"""Attempt invalidation after commit; the database outbox survives process failures."""

from sqlalchemy import event

from app.adapters.outbound.metrics.request_timing import ObservedAsyncSession, ObservedSession
from app.adapters.outbound.persistence.models import AboutProfile, ProjectRecord


class ContentSyncSession(ObservedSession):
    pass


@event.listens_for(ContentSyncSession, "before_flush")
def track_content(session, *_):
    if any(
        isinstance(row, (ProjectRecord, AboutProfile))
        for row in session.new | session.dirty | session.deleted
    ):
        session.info["content_changed"] = True


@event.listens_for(ContentSyncSession, "after_commit")
def committed(session):
    if not session.in_nested_transaction() and session.info.pop("content_changed", False):
        session.info["content_committed"] = True


@event.listens_for(ContentSyncSession, "after_rollback")
def rolled_back(session):
    session.info.pop("content_changed", None)


class ContentSession(ObservedAsyncSession):
    sync_session_class = ContentSyncSession

    async def __aexit__(self, *args):
        committed = self.info.get("content_committed", False)
        cache = self.info.get("query_cache")
        await super().__aexit__(*args)
        if committed and cache:
            await cache.synchronize()
