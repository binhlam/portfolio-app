import os
import re

model_code = """
class AboutProfile(Base):
    __tablename__ = "about_profile"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(250))
    body: Mapped[list] = mapped_column(JSONB)
    resume_url: Mapped[str] = mapped_column(String(250), nullable=True)
    email: Mapped[str] = mapped_column(String(100), nullable=True)
    linkedin: Mapped[str] = mapped_column(String(250), nullable=True)
    github: Mapped[str] = mapped_column(String(250), nullable=True)
    experience: Mapped[list] = mapped_column(JSONB)
    education: Mapped[list] = mapped_column(JSONB)
    tech_stack: Mapped[list] = mapped_column(JSONB)
    photo_base64: Mapped[str] = mapped_column(Text, nullable=True)
"""

path = "backend/app/adapters/outbound/persistence/models.py"
with open(path, "r") as f:
    content = f.read()

if "AboutProfile" not in content:
    with open(path, "a") as f:
        f.write("\n" + model_code + "\n")
    print("Added AboutProfile to models.py")
