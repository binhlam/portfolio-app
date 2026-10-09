from sqlalchemy import Boolean, Integer, String, Text, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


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
    archive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


from sqlalchemy import DateTime
from sqlalchemy.sql import func

class PageView(Base):
    __tablename__ = "page_views"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column(String(250))
    ip_address: Mapped[str] = mapped_column(String(50))
    country: Mapped[str] = mapped_column(String(100), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())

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
    photo_base64: Mapped[str] = mapped_column(Text, nullable=True)

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(250), unique=True)
    role: Mapped[str] = mapped_column(String(50), server_default="user")
