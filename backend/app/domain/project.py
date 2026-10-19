from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Section:
    heading: str
    paragraphs: tuple[str, ...]


@dataclass(frozen=True)
class Evidence:
    label: str
    detail: str


@dataclass(frozen=True)
class Project:
    id: str
    title: str
    summary: str
    year: str
    context: str
    project_type: str
    technologies: tuple[str, ...]
    thumbnail: str
    contributions: tuple[str, ...]
    sections: tuple[Section, ...]
    evidence: tuple[Evidence, ...]
    limitations: tuple[str, ...]
    status: str
    body_html: str | None
    archive: bool = False
    display_order: int = 0
    revision: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


class ProjectNotFound(Exception):
    pass


class InvalidProjectOrder(ValueError):
    """The supplied order no longer matches the complete project category."""
