import io

import pytest

from app.adapters.outbound.parsers.unified_document_parser import UnifiedDocumentParser


async def test_csv_is_bounded_and_reports_truncation():
    doc = await UnifiedDocumentParser().parse_document(
        ("title,role\n" + "Project,Engineer\n" * 1000).encode(), "test.csv", "text/csv"
    )
    assert (
        "title | role" in doc.text_content and len(doc.tables) == 100 and doc.metadata["truncated"]
    )


async def test_valid_docx_and_xlsx():
    from docx import Document
    from openpyxl import Workbook

    doc = Document()
    doc.add_paragraph("Supported content")
    stream = io.BytesIO()
    doc.save(stream)
    parsed = await UnifiedDocumentParser().parse_document(stream.getvalue(), "case.docx")
    assert "Supported content" in parsed.text_content
    book = Workbook()
    book.active.append(["Name", "Role"])
    book.active.append(["Project", "Engineer"])
    stream = io.BytesIO()
    book.save(stream)
    parsed = await UnifiedDocumentParser().parse_document(stream.getvalue(), "case.xlsx")
    assert "Project | Engineer" in parsed.text_content


@pytest.mark.parametrize(
    "filename,raw",
    [
        ("legacy.doc", b"binary"),
        ("legacy.xls", b"binary"),
        ("broken.pdf", b"not PDF"),
        ("broken.docx", b"broken"),
        ("unknown.exe", b"binary"),
        ("empty.txt", b""),
    ],
)
async def test_unsupported_or_invalid_documents_fail_explicitly(filename, raw):
    with pytest.raises(Exception):
        await UnifiedDocumentParser().parse_document(raw, filename)


async def test_oversized_document_is_rejected():
    with pytest.raises(ValueError):
        await UnifiedDocumentParser().parse_document(b"x" * (8 * 1024 * 1024 + 1), "large.txt")


@pytest.mark.parametrize("too_large", [False, True])
async def test_upload_spool_is_closed_before_parsing_even_when_oversized(tmp_path, too_large):
    from tempfile import SpooledTemporaryFile

    from fastapi import HTTPException, UploadFile

    from app.adapters.inbound.http.transient_uploads import read_transient_upload

    spool = SpooledTemporaryFile(max_size=1, dir=tmp_path)
    spool.write(b"source document" + (b"x" * 1024 if too_large else b""))
    spool.seek(0)
    assert spool._rolled
    upload = UploadFile(file=spool, filename="private-cv.pdf")
    if too_large:
        with pytest.raises(HTTPException) as error:
            await read_transient_upload(upload, 100)
        assert error.value.status_code == 413
    else:
        assert await read_transient_upload(upload, 100) == b"source document"
    assert spool.closed
    assert list(tmp_path.iterdir()) == []


async def test_upload_read_failure_still_closes_source():
    from unittest.mock import AsyncMock

    from app.adapters.inbound.http.transient_uploads import read_transient_upload

    upload = AsyncMock()
    upload.read.side_effect = OSError("read failure")
    with pytest.raises(OSError):
        await read_transient_upload(upload, 100)
    upload.close.assert_awaited_once()
