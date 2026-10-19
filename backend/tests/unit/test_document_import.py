import base64
import io

import pytest
from PIL import Image

from app.adapters.outbound.parsers.unified_document_parser import UnifiedDocumentParser
from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.application.ports.document_parser import DocumentImportLimitError
from tests.document_helpers import MemoryS3, article_docx, article_pdf


async def test_word_keeps_block_order_headings_tables_and_private_image_bytes():
    parsed = await UnifiedDocumentParser().parse_document(article_docx(), "source.docx")
    assert parsed.text_content.index("before the table") < parsed.text_content.index("| Case | Expected |") < parsed.text_content.index("after the table")
    assert "# Source article" in parsed.text_content and "## Limitations" in parsed.text_content
    assert len(parsed.images) == 1 and "document-image:" + parsed.images[0]["sha256"] in parsed.text_content
    with Image.open(io.BytesIO(base64.b64decode(parsed.images[0]["data_base64"]))) as image:
        assert image.size == (80, 40)
    assert parsed.metadata["structure_preserved"] is True


async def test_pdf_extracts_embedded_raster_image_and_page_reference():
    parsed = await UnifiedDocumentParser().parse_document(article_pdf(), "source.pdf")
    assert "Source article body." in parsed.text_content
    assert len(parsed.images) == 1 and parsed.images[0]["label"] == "Page 1 image 1"
    assert parsed.metadata["embedded_raster_images"] == 1


async def test_image_only_pdf_still_requires_ocr():
    with pytest.raises(ValueError, match="OCR"):
        await UnifiedDocumentParser().parse_document(article_pdf(with_text=False), "scan.pdf")


async def test_long_article_is_rejected_instead_of_silently_truncated():
    with pytest.raises(DocumentImportLimitError, match="60000"):
        await UnifiedDocumentParser().parse_document(b"a" * 60001, "large.txt")


async def test_extracted_image_upload_is_immutable_and_safe_to_retry():
    parsed = await UnifiedDocumentParser().parse_document(article_docx(), "source.docx")
    asset = parsed.images[0]
    s3 = MemoryS3()
    media = MediaStorageAdapter(use_s3=True, s3_bucket_name="fixture", cdn_base_url="https://cdn.example.test", s3_client=s3)
    one = media.store_document_image(asset)
    two = media.store_document_image(asset)
    assert one == two and len(s3.uploads) == 1
    assert s3.objects[("fixture", s3.uploads[0])][1]["Metadata"]["portfolio-sha256"] == asset["sha256"]
    with pytest.raises(ValueError, match="digest"):
        media.store_document_image({**asset, "sha256": "0" * 64})
