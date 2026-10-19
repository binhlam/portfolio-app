"""Bounded text extraction. Unsupported or unreadable documents fail explicitly."""

import asyncio
import csv
import io
import itertools
import zipfile
from pathlib import Path

from app.adapters.outbound.parsers.document_images import DocumentImages
from app.application.ports.document_parser import DocumentImportLimitError, ParsedDocument


class UnifiedDocumentParser:
    async def parse_document(self, file_bytes, filename, mime_type=None):
        if not file_bytes or len(file_bytes) > 8 * 1024 * 1024:
            raise ValueError("Document must contain 1 byte to 8 MB")
        return await asyncio.to_thread(self._parse, file_bytes, filename, mime_type)

    def _parse(self, raw, filename, mime_type):
        ext = Path(filename).suffix.lower()
        text = ""
        metadata = {}
        tables = []
        images = DocumentImages()
        if ext in {".docx", ".xlsx"}:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entries = archive.infolist()
                if len(entries) > 2000 or sum(e.file_size for e in entries) > 64 * 1024 * 1024:
                    raise ValueError("Expanded document exceeds limits")
                if any(e.file_size > 200 * max(e.compress_size, 1) for e in entries):
                    raise ValueError("Document compression exceeds limits")
        if ext == ".docx":
            from docx import Document
            from docx.oxml.ns import qn
            from docx.table import Table
            from docx.text.paragraph import Paragraph

            doc = Document(io.BytesIO(raw))
            if len(doc.paragraphs) > 2000 or len(doc.tables) > 30:
                raise DocumentImportLimitError("Word document exceeds 2000 paragraphs or 30 tables. Split it before importing.")
            chunks = []
            for block in doc.element.body:
                if block.tag == qn("w:p"):
                    paragraph = Paragraph(block, doc)
                    text_part = paragraph.text.strip()
                    style = paragraph.style.name.lower() if paragraph.style else ""
                    if text_part:
                        if style == "title":
                            text_part = "# " + text_part
                        elif style.startswith("heading ") and style[8:].isdigit():
                            text_part = "#" * min(int(style[8:]) + 1, 6) + " " + text_part
                        elif "code" in style or ("\n" in text_part and any((r.font.name or "").lower() in {"courier new", "consolas"} for r in paragraph.runs)):
                            text_part = "```\n" + text_part + "\n```"
                        chunks.append(text_part)
                    for blip in block.iter(qn("a:blip")):
                        relationship = blip.get(qn("r:embed"))
                        if relationship:
                            part = doc.part.related_parts[relationship]
                            chunks.append(images.add(part.blob, label=f"Document image {len(images.items) + 1}"))
                elif block.tag == qn("w:tbl"):
                    table = Table(block, doc)
                    if len(table.rows) > 100 or any(len(row.cells) > 30 for row in table.rows):
                        raise DocumentImportLimitError("A Word table exceeds 100 rows or 30 columns. Split it before importing.")
                    rows = [[cell.text for cell in row.cells] for row in table.rows]
                    if any(len(cell) > 2000 for row in rows for cell in row):
                        raise DocumentImportLimitError("A Word table cell exceeds 2000 characters. Split it before importing.")
                    tables.extend(rows)
                    for index, row in enumerate(rows):
                        chunks.append("| " + " | ".join(cell.replace("|", "\\|").replace("\n", "<br>") for cell in row) + " |")
                        if index == 0:
                            chunks.append("| " + " | ".join("---" for _ in row) + " |")
            text = "\n\n".join(chunks)
            metadata = {"total_paragraphs": len(doc.paragraphs), "total_tables": len(doc.tables), "bounded": True, "structure_preserved": True}
        elif ext == ".pdf":
            from pypdf import PdfReader

            if not raw.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF")
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise ValueError("Encrypted PDFs are unsupported")
            if len(reader.pages) > 100:
                raise DocumentImportLimitError("PDF exceeds 100 pages. Split it before importing.")
            chunks = []
            for index, page in enumerate(reader.pages, 1):
                page_text = page.extract_text() or ""
                chunks.append(page_text)
                for image in page.images:
                    chunks.append(images.add(image.data, label=f"Page {index} image {len(images.items) + 1}"))
            text = "\n\n".join(chunks)
            metadata = {"num_pages": len(reader.pages), "text_only": not bool(images.items), "embedded_raster_images": len(images.items)}
        elif ext == ".xlsx":
            from openpyxl import load_workbook

            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            try:
                chunks = []
                for sheet in workbook.worksheets[:10]:
                    rows = [
                        [str(c if c is not None else "")[:2000] for c in row]
                        for row in sheet.iter_rows(
                            min_row=1,
                            max_row=min(sheet.max_row or 100, 100),
                            max_col=min(sheet.max_column or 30, 30),
                            values_only=True,
                        )
                    ]
                    tables.extend(rows)
                    chunks.append(
                        "Sheet: " + sheet.title + "\n" + "\n".join(" | ".join(r) for r in rows)
                    )
                text = "\n\n".join(chunks)
                metadata = {"sheets": workbook.sheetnames, "bounded": True}
            finally:
                workbook.close()
        elif ext == ".csv":
            decoded = raw.decode("utf-8-sig")
            rows = list(itertools.islice(csv.reader(io.StringIO(decoded)), 101))
            tables = [row[:30] for row in rows[:100]]
            text = "\n".join(" | ".join(r) for r in tables)
            metadata = {"row_count_observed": len(rows), "truncated": len(rows) > 100}
        elif ext in {".txt", ".md"}:
            text = raw.decode("utf-8-sig")
        else:
            raise ValueError("Supported documents: DOCX, PDF, XLSX, CSV, TXT and MD")
        if not text.strip() or (ext == ".pdf" and not any((p.extract_text() or "").strip() for p in reader.pages)):
            raise ValueError("No extractable text; scanned PDFs need OCR before upload")
        if len(text) > 60000:
            raise DocumentImportLimitError("Document exceeds 60000 extracted characters. Split it before importing; no partial article was prepared.")
        return ParsedDocument(
            filename=filename,
            mime_type=mime_type or "text/plain",
            text_content=text,
            tables=tables[:100],
            metadata=metadata,
            images=list(images.items.values()),
        )
