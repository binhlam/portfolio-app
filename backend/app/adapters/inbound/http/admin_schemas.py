"""One validated contract shared by HTTP review and FastMCP tools."""

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,99}$")]
Category = Literal["Academic project", "Professional project", "Personal project"]
Status = Literal["draft", "published"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SectionInput(StrictModel):
    heading: str = Field(max_length=250)
    paragraphs: list[str] = Field(default_factory=list, max_length=100)


class EvidenceInput(StrictModel):
    label: str = Field(max_length=250)
    detail: str = Field(max_length=10000)


class ProjectPatch(StrictModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    summary: str | None = Field(default=None, max_length=10000)
    year: str | None = Field(default=None, max_length=20)
    context: str | None = Field(default=None, max_length=10000)
    project_type: Category | None = None
    technologies: list[str] | None = Field(default=None, max_length=100)
    thumbnail: str | None = Field(default=None, max_length=250)
    contributions: list[str] | None = Field(default=None, max_length=100)
    sections: list[SectionInput] | None = Field(default=None, max_length=100)
    evidence: list[EvidenceInput] | None = Field(default=None, max_length=100)
    limitations: list[str] | None = Field(default=None, max_length=100)
    status: Status | None = None
    body_html: str | None = Field(default=None, max_length=200000)
    archive: bool | None = None

    @model_validator(mode="after")
    def reject_null_fields(self):
        if any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("Omit unchanged fields; use an empty string or list to clear a field.")
        return self


class BodyEdit(BaseModel):
    """One exact-match edit to a stored article body. Whitespace is significant, so it is not stripped."""

    model_config = ConfigDict(extra="forbid")
    action: Literal["replace", "insert_before", "insert_after", "delete"]
    find: str = Field(min_length=1, max_length=20000)
    html: str = Field(default="", max_length=100000)

    @model_validator(mode="after")
    def require_html_for_insertions(self):
        if self.action != "delete" and not self.html:
            raise ValueError("replace and insert actions need html; use delete to remove text.")
        return self


class ProjectCreate(StrictModel):
    id: Slug
    title: str = Field(min_length=1, max_length=250)
    summary: str = Field(max_length=10000)
    year: str = Field(max_length=20)
    context: str = Field(max_length=10000)
    project_type: Category
    technologies: list[str] = Field(default_factory=list, max_length=100)
    thumbnail: str = Field(default="", max_length=250)
    contributions: list[str] = Field(default_factory=list, max_length=100)
    sections: list[SectionInput] = Field(default_factory=list, max_length=100)
    evidence: list[EvidenceInput] = Field(default_factory=list, max_length=100)
    limitations: list[str] = Field(default_factory=list, max_length=100)
    status: Status = "draft"
    body_html: str = Field(default="", max_length=200000)
    archive: bool = False


class ProfileExperience(StrictModel):
    period: str = Field(default="", max_length=100)
    company: str = Field(default="", max_length=250)
    role: str = Field(default="", max_length=250)
    location: str = Field(default="", max_length=250)


class ProfileEducation(StrictModel):
    period: str = Field(default="", max_length=100)
    degree: str = Field(default="", max_length=250)
    institution: str = Field(default="", max_length=250)
    location: str = Field(default="", max_length=250)
    details: str = Field(default="", max_length=10000)
    achievement: str = Field(default="", max_length=2000)


class ProfileTechCategory(StrictModel):
    category: str = Field(max_length=150)
    items: list[str] = Field(default_factory=list, max_length=100)


class ProfilePatch(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=250)
    body: list[str] | None = Field(default=None, max_length=100)
    resume_url: str | None = Field(default=None, max_length=250)
    email: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=100)
    linkedin: str | None = Field(default=None, max_length=250)
    github: str | None = Field(default=None, max_length=250)
    experience: list[ProfileExperience] | None = Field(default=None, max_length=100)
    education: list[ProfileEducation] | None = Field(default=None, max_length=100)
    tech_stack: list[ProfileTechCategory] | None = Field(default=None, max_length=100)
    photo_base64: str | None = Field(default=None, max_length=2000000)

    @field_validator("linkedin", "github", mode="before")
    @classmethod
    def normalize_bare_social_link(cls, value):
        if isinstance(value, str):
            value = value.strip()
            # CVs often print recognizable public profile URLs without a scheme.
            # Other values remain subject to the existing safe-URL validation.
            if "://" not in value and not value.startswith(("/", "\\")):
                parsed = urlsplit("https://" + value)
                if parsed.netloc.lower() in {"linkedin.com", "www.linkedin.com", "github.com", "www.github.com"}:
                    return "https://" + value
        return value

    @model_validator(mode="after")
    def required_fields_not_null(self):
        for key in self.model_fields_set & {
            "name",
            "title",
            "body",
            "experience",
            "education",
            "tech_stack",
        }:
            if getattr(self, key) is None:
                raise ValueError(
                    "Use empty lists/text rather than null for required profile fields"
                )
        return self


class DashboardWidget(StrictModel):
    id: Slug
    title: str = Field(min_length=1, max_length=100)
    metric: Literal["total_views", "unique_visitors", "daily_views", "post_stats", "countries"]
    chart: Literal["stat", "line", "bar", "table"]
    width: Literal["half", "full"] = "full"

    @model_validator(mode="after")
    def compatible(self):
        if (self.metric in {"total_views", "unique_visitors"}) != (self.chart == "stat"):
            raise ValueError(
                "Single-value metrics require stat; grouped metrics require line/bar/table."
            )
        return self


class DashboardInput(StrictModel):
    title: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=2000)
    widgets: list[DashboardWidget] = Field(min_length=1, max_length=20)
    path_filter: str = Field(default="", max_length=250, pattern=r"^(/[^\s]*)?$")

    @model_validator(mode="after")
    def unique_widgets(self):
        if len({w.id for w in self.widgets}) != len(self.widgets):
            raise ValueError("Widget IDs must be unique.")
        return self


class DecisionInput(StrictModel):
    revision: int = Field(ge=1)
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    idempotency_key: str = Field(min_length=16, max_length=100)


class ChatInput(StrictModel):
    command: str = Field(min_length=1, max_length=8000)
    conversation_id: str = Field(pattern=r"^[a-zA-Z0-9-]{16,100}$")
    proposal_id: str | None = Field(default=None, max_length=100)
    revision: int | None = Field(default=None, ge=1)
    page: str = Field(default="/admin", max_length=250)
