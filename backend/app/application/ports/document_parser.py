from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class DocumentImportLimitError(ValueError):
    """A safe, source-free explanation of a document import limit."""


@dataclass(frozen=True)
class ParsedDocument:
    filename: str
    mime_type: str
    text_content: str
    tables: list[list[str]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    images: list[dict[str, Any]] = field(default_factory=list, repr=False)


class DocumentParserPort(Protocol):
    async def parse_document(
        self,
        file_bytes: bytes,
        filename: str,
        mime_type: str | None = None,
    ) -> ParsedDocument:
        """Parse raw document bytes (docx, pdf, xlsx, csv) into structured text and tables."""
        ...
