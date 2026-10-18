from __future__ import annotations

import csv
import io
import logging
from typing import Any

from app.application.ports.document_parser import DocumentParserPort, ParsedDocument

logger = logging.getLogger("document.parser")


class UnifiedDocumentParser(DocumentParserPort):
    """Parses diverse enterprise documents (DOCX, PDF, XLSX, CSV) into structured text."""

    async def parse_document(
        self,
        file_bytes: bytes,
        filename: str,
        mime_type: str | None = None,
    ) -> ParsedDocument:
        ext = filename.lower().split(".")[-1] if "." in filename else ""

        if ext in ("docx", "doc"):
            return self._parse_docx(file_bytes, filename)
        elif ext == "pdf":
            return self._parse_pdf(file_bytes, filename)
        elif ext in ("xlsx", "xls"):
            return self._parse_xlsx(file_bytes, filename)
        elif ext == "csv":
            return self._parse_csv(file_bytes, filename)
        else:
            # Fallback to UTF-8 text decoding
            try:
                text = file_bytes.decode("utf-8")
            except UnicodeDecodeError:
                text = file_bytes.decode("latin-1", errors="replace")
            return ParsedDocument(
                filename=filename,
                mime_type=mime_type or "text/plain",
                text_content=text,
            )

    def _parse_docx(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        try:
            import docx

            doc = docx.Document(io.BytesIO(file_bytes))
            sections: list[str] = []
            tables_data: list[list[str]] = []

            for paragraph in doc.paragraphs:
                text = paragraph.text.strip()
                if not text:
                    continue
                style_name = (paragraph.style.name if paragraph.style else "").lower()
                if "heading 1" in style_name:
                    sections.append(f"# {text}")
                elif "heading 2" in style_name:
                    sections.append(f"## {text}")
                elif "heading 3" in style_name:
                    sections.append(f"### {text}")
                elif "list" in style_name or style_name.startswith("bullet"):
                    sections.append(f"- {text}")
                else:
                    sections.append(text)

            for table in doc.tables:
                table_rows: list[str] = []
                for row_idx, row in enumerate(table.rows):
                    row_cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                    row_line = "| " + " | ".join(row_cells) + " |"
                    table_rows.append(row_line)
                    tables_data.append(row_cells)
                    if row_idx == 0:
                        table_rows.append("| " + " | ".join(["---"] * len(row_cells)) + " |")
                if table_rows:
                    sections.append("\n" + "\n".join(table_rows) + "\n")

            full_text = "\n\n".join(sections)
            return ParsedDocument(
                filename=filename,
                mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                text_content=full_text,
                tables=tables_data,
                metadata={"total_paragraphs": len(doc.paragraphs), "total_tables": len(doc.tables)},
            )
        except Exception as exc:
            logger.warning(f"python-docx error for '{filename}': {exc}. Using stdlib zipfile/xml parser.")
            try:
                import xml.etree.ElementTree as ET
                import zipfile

                with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
                    xml_content = z.read("word/document.xml")
                root = ET.fromstring(xml_content)
                ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
                paragraphs = []
                for p in root.iterfind(".//w:p", ns):
                    texts = [t.text for t in p.iterfind(".//w:t", ns) if t.text]
                    if texts:
                        paragraphs.append("".join(texts))
                full_text = "\n\n".join(paragraphs)
                return ParsedDocument(
                    filename=filename,
                    mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    text_content=full_text,
                    metadata={"fallback": "stdlib_xml"},
                )
            except Exception:
                return ParsedDocument(
                    filename=filename,
                    mime_type="application/octet-stream",
                    text_content=file_bytes.decode("utf-8", errors="ignore"),
                )

    def _parse_pdf(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        try:
            import pypdf

            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            pages_text: list[str] = []

            for idx, page in enumerate(reader.pages):
                extracted = page.extract_text() or ""
                pages_text.append(f"--- Page {idx + 1} ---\n{extracted.strip()}")

            full_text = "\n\n".join(pages_text)
            return ParsedDocument(
                filename=filename,
                mime_type="application/pdf",
                text_content=full_text,
                metadata={"num_pages": len(reader.pages)},
            )
        except Exception as exc:
            logger.warning(f"Error parsing PDF '{filename}': {exc}. Falling back to raw text.")
            return ParsedDocument(
                filename=filename,
                mime_type="application/pdf",
                text_content=file_bytes.decode("utf-8", errors="ignore"),
            )

    def _parse_xlsx(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
            sheet_summaries: list[str] = []
            tables_data: list[list[str]] = []

            for sheet_name in wb.sheetnames:
                sheet = wb[sheet_name]
                sheet_lines: list[str] = [f"### Sheet: {sheet_name}"]
                rows = list(sheet.iter_rows(values_only=True))
                if not rows:
                    continue

                # Header
                header = [str(c if c is not None else "").strip() for c in rows[0]]
                if any(header):
                    sheet_lines.append("| " + " | ".join(header) + " |")
                    sheet_lines.append("| " + " | ".join(["---"] * len(header)) + " |")
                    tables_data.append(header)

                for r in rows[1:50]:  # limit to top 50 rows per sheet for compact context
                    row_vals = [str(c if c is not None else "").strip().replace("\n", " ") for c in r]
                    if any(row_vals):
                        sheet_lines.append("| " + " | ".join(row_vals) + " |")
                        tables_data.append(row_vals)

                if len(rows) > 51:
                    sheet_lines.append(f"... ({len(rows) - 51} more rows truncated)")

                sheet_summaries.append("\n".join(sheet_lines))

            full_text = "\n\n".join(sheet_summaries)
            return ParsedDocument(
                filename=filename,
                mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                text_content=full_text,
                tables=tables_data,
                metadata={"sheets": wb.sheetnames},
            )
        except Exception as exc:
            logger.warning(f"Error parsing XLSX '{filename}': {exc}. Falling back to plain text.")
            return ParsedDocument(
                filename=filename,
                mime_type="application/octet-stream",
                text_content=file_bytes.decode("utf-8", errors="ignore"),
            )

    def _parse_csv(self, file_bytes: bytes, filename: str) -> ParsedDocument:
        try:
            text = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = file_bytes.decode("latin-1", errors="replace")

        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        lines: list[str] = []
        tables_data: list[list[str]] = []

        if rows:
            header = rows[0]
            lines.append("| " + " | ".join(header) + " |")
            lines.append("| " + " | ".join(["---"] * len(header)) + " |")
            tables_data.append(header)

            for r in rows[1:100]:  # Up to 100 rows
                lines.append("| " + " | ".join(r) + " |")
                tables_data.append(r)

            if len(rows) > 101:
                lines.append(f"... ({len(rows) - 101} more rows truncated)")

        return ParsedDocument(
            filename=filename,
            mime_type="text/csv",
            text_content="\n".join(lines),
            tables=tables_data,
            metadata={"row_count": len(rows)},
        )
