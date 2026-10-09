from dataclasses import asdict, dataclass
from typing import Any

@dataclass(frozen=True)
class Profile:
    name: str
    title: str
    body: tuple[str, ...]
    email: str | None
    linkedin: str | None
    github: str | None
    experience: tuple[dict[str, Any], ...]
    education: tuple[dict[str, Any], ...]
    tech_stack: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict:
        return asdict(self)
