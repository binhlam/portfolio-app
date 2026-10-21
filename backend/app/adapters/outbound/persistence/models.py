from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


class ProjectRecord(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    title: Mapped[str] = mapped_column(String(250))
    summary: Mapped[str] = mapped_column(Text)
    year: Mapped[str] = mapped_column(String(20))
    context: Mapped[str] = mapped_column(Text)
    project_type: Mapped[str] = mapped_column(String(50), server_default="Academic project")
    technologies: Mapped[list] = mapped_column(JSONB)
    thumbnail: Mapped[str] = mapped_column(String(250), nullable=True, server_default="")
    contributions: Mapped[list] = mapped_column(JSONB)
    sections: Mapped[list] = mapped_column(JSONB)
    evidence: Mapped[list] = mapped_column(JSONB)
    limitations: Mapped[list] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), server_default="published")
    body_html: Mapped[str] = mapped_column(Text, nullable=True)
    archive: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    display_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )


class PageView(Base):
    __tablename__ = "page_views"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column(String(250))
    ip_address: Mapped[str] = mapped_column(String(50))
    country: Mapped[str] = mapped_column(String(100), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnalyticsExcludedIP(Base):
    __tablename__ = "analytics_excluded_ips"
    ip_address: Mapped[str] = mapped_column(String(50), primary_key=True)


class VisitorChatEvent(Base):
    __tablename__ = "visitor_chat_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    ip_address: Mapped[str] = mapped_column(String(50))
    country: Mapped[str] = mapped_column(String(100))
    project_id: Mapped[str | None] = mapped_column(String(100), nullable=True)


class AboutProfile(Base):
    __tablename__ = "about_profile"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(250))
    body: Mapped[list] = mapped_column(JSONB)
    resume_url: Mapped[str] = mapped_column(String(250), nullable=True)
    email: Mapped[str] = mapped_column(String(100), nullable=True)
    phone: Mapped[str] = mapped_column(String(100), nullable=True)
    linkedin: Mapped[str] = mapped_column(String(250), nullable=True)
    github: Mapped[str] = mapped_column(String(250), nullable=True)
    experience: Mapped[list] = mapped_column(JSONB)
    education: Mapped[list] = mapped_column(JSONB)
    tech_stack: Mapped[list] = mapped_column(JSONB)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    photo_base64: Mapped[str] = mapped_column(Text, nullable=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(250), unique=True)
    role: Mapped[str] = mapped_column(String(50), server_default="user")


class AdminSessionRecord(Base):
    __tablename__ = "admin_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(250))
    expires_at: Mapped[int] = mapped_column(Integer, index=True)


class AdminConversationRecord(Base):
    __tablename__ = "admin_conversations"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    owner: Mapped[str] = mapped_column(String(250))
    messages: Mapped[list] = mapped_column(JSONB, default=list)
    active_proposal_id: Mapped[str | None] = mapped_column(String(100), nullable=True)


class AdminProposalRecord(Base):
    __tablename__ = "admin_proposals"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    owner: Mapped[str] = mapped_column(String(250), index=True)
    conversation_id: Mapped[str] = mapped_column(String(100), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="idle")
    operations: Mapped[list] = mapped_column(JSONB, default=list)
    digest: Mapped[str] = mapped_column(String(64), default="")
    expires_at: Mapped[int] = mapped_column(Integer)
    lease_id: Mapped[str] = mapped_column(String(100), default="")
    lease_until: Mapped[int] = mapped_column(Integer, default=0)
    idempotency_key: Mapped[str] = mapped_column(String(100), default="")
    result: Mapped[dict] = mapped_column(JSONB, default=dict)


class AdminDashboardRecord(Base):
    __tablename__ = "admin_dashboards"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    widgets: Mapped[list] = mapped_column(JSONB)
    path_filter: Mapped[str] = mapped_column(String(250), default="")
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class AdminEffectRecord(Base):
    __tablename__ = "admin_effects"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    proposal_id: Mapped[str] = mapped_column(String(100), index=True)
    resource: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(30), default="queued")
    started_at: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    result: Mapped[dict] = mapped_column(JSONB, default=dict)


class CacheInvalidationRecord(Base):
    """Committed content changes awaiting Redis invalidation and publication."""

    __tablename__ = "cache_invalidations"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
