"""Private visitor history, separate from public content and model context."""

import logging
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.adapters.outbound.persistence.models import AnalyticsExcludedIP, VisitorChatEvent

logger = logging.getLogger(__name__)


async def exclude_ip(sessions, ip):
    if ip:
        async with sessions() as session, session.begin():
            await session.execute(insert(AnalyticsExcludedIP).values(ip_address=ip).on_conflict_do_nothing())


async def chats_today(sessions) -> int:
    """Visitor questions recorded since 00:00 UTC; the basis of the daily chat limit."""
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    async with sessions() as session:
        return await session.scalar(
            select(func.count(VisitorChatEvent.id)).where(VisitorChatEvent.created_at >= start)) or 0


async def record_chat(sessions, *, ip, country_lookup, question, answer, status, source, project_id):
    """Best effort after the response; never log content/IP to application logs."""
    try:
        async with sessions() as session:
            if await session.get(AnalyticsExcludedIP, ip):
                return
        country = await country_lookup(ip)
        async with sessions() as session, session.begin():
            # Recheck after geolocation in case the owner just opened Admin.
            if await session.get(AnalyticsExcludedIP, ip):
                return
            session.add(VisitorChatEvent(
                id=str(uuid4()), question=question, answer=answer, status=status,
                source=source, ip_address=ip, country=country, project_id=project_id,
            ))
    except Exception:
        logger.warning("Visitor chat history could not be saved")


async def read_chats(sessions, *, page, page_size):
    visible = VisitorChatEvent.ip_address.not_in(select(AnalyticsExcludedIP.ip_address))
    async with sessions() as session:
        total = await session.scalar(select(func.count()).select_from(VisitorChatEvent).where(visible))
        rows = (await session.scalars(select(VisitorChatEvent).where(visible)
            .order_by(VisitorChatEvent.created_at.desc(), VisitorChatEvent.id.desc())
            .offset((page - 1) * page_size).limit(page_size))).all()
        return {"total": total, "page": page, "page_size": page_size, "items": [
            {"id": row.id, "created_at": row.created_at.isoformat(), "question": row.question,
             "answer": row.answer, "status": row.status, "source": row.source,
             "ip_address": row.ip_address, "country": row.country, "project_id": row.project_id}
            for row in rows
        ]}


async def delete_chat(sessions, event_id):
    async with sessions() as session, session.begin():
        result = await session.execute(delete(VisitorChatEvent).where(VisitorChatEvent.id == event_id))
        return result.rowcount > 0
