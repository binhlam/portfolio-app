import io
import pytest

from app.adapters.outbound.parsers.unified_document_parser import UnifiedDocumentParser


@pytest.mark.asyncio
async def test_parse_csv_document():
    parser = UnifiedDocumentParser()
    csv_bytes = b"title,role,technologies\nAI Warehouse,Lead,Python;FastAPI\nSAML SSO,Engineer,Ruby"

    doc = await parser.parse_document(csv_bytes, "test.csv", "text/csv")
    assert doc.filename == "test.csv"
    assert doc.mime_type == "text/csv"
    assert "| title | role | technologies |" in doc.text_content
    assert "| AI Warehouse | Lead | Python;FastAPI |" in doc.text_content
    assert doc.metadata["row_count"] == 3


@pytest.mark.asyncio
async def test_parse_xlsx_document():
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Projects"
    ws.append(["Project Name", "Category", "Status"])
    ws.append(["Tiki Logistics", "Professional project", "Published"])

    stream = io.BytesIO()
    wb.save(stream)
    xlsx_bytes = stream.getvalue()

    parser = UnifiedDocumentParser()
    doc = await parser.parse_document(xlsx_bytes, "projects.xlsx")
    assert doc.filename == "projects.xlsx"
    assert "### Sheet: Projects" in doc.text_content
    assert "| Project Name | Category | Status |" in doc.text_content
    assert "| Tiki Logistics | Professional project | Published |" in doc.text_content


@pytest.mark.asyncio
async def test_parse_docx_stdlib_fallback():
    import zipfile

    # Build a minimal valid docx in-memory with zipfile
    xml_content = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        b'<w:body>'
        b'<w:p><w:r><w:t>Project Overview: AI Warehouse</w:t></w:r></w:p>'
        b'<w:p><w:r><w:t>Built with Python and FastAPI.</w:t></w:r></w:p>'
        b'</w:body>'
        b'</w:document>'
    )
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("word/document.xml", xml_content)
    docx_bytes = stream.getvalue()

    parser = UnifiedDocumentParser()
    doc = await parser.parse_document(docx_bytes, "spec.docx")
    assert "Project Overview: AI Warehouse" in doc.text_content
    assert "Built with Python and FastAPI." in doc.text_content
